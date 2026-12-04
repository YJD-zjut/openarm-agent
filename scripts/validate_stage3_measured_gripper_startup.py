#!/usr/bin/env python3
"""One approved low-pose activation of archived task control, with passive CAN log."""
import hashlib
import argparse
import json
import math
from pathlib import Path
import socket
import struct
import threading
import time

import rclpy
from controller_manager_msgs.srv import ListControllers, ListHardwareComponents, SetHardwareComponentState


def classify_feedback(can_id, data):
    """Keep parameter replies separate from packed MIT state feedback.

    Parameter header: uint16 motor ID, opcode 0x33/0x55, RID, value.
    A state position byte can also equal an opcode, so opcode alone is NOT
    sufficient. Raw frames remain logged by the caller in either case.
    """
    if not 17 <= can_id <= 24 or len(data) != 8:
        return {}
    motor=can_id-16
    if data[0]==motor and data[1]==0 and data[2] in (0x33,0x55):
        return {'frame_kind':'parameter_response','motor_id':motor,
                'parameter_opcode':data[2],'parameter_rid':data[3]}
    return {'frame_kind':'state_feedback',
            'actual_q_rad':int.from_bytes(data[1:3],'big')*25/65535-12.5,
            'state_code':data[0]>>4}


def main():
    root = Path(__file__).resolve().parents[1]
    parser = argparse.ArgumentParser()
    parser.add_argument('--reviewed-start', type=Path)
    parser.add_argument('--deployment-manifest', type=Path)
    parser.add_argument('--camera-removed', action='store_true')
    parser.add_argument('--gripper-feedback-bound-rad', type=float, choices=(.030, .035), default=.030)
    args = parser.parse_args()
    staging = root / 'generated/stage3_recovery_20261023/staging'
    manifest = json.loads((args.deployment_manifest or staging / 'manifest.json').read_text())
    assert hashlib.sha256(Path(manifest['library']).read_bytes()).hexdigest() == manifest['library_sha256']
    loaded = []
    for path in Path('/proc').glob('[0-9]*/maps'):
        try:
            libraries = sorted({line.split()[-1] for line in path.read_text().splitlines() if 'libopenarm_hardware.so' in line})
            if libraries:
                loaded.append({'pid': int(path.parent.name), 'libraries': libraries})
        except (PermissionError, FileNotFoundError, ProcessLookupError):
            pass
    assert len(loaded)==1 and loaded[0]['libraries']==[manifest['library']], loaded
    output = root / ('logs/stage3_recovery_hold_' + time.strftime('%Y%m%d_%H%M%S'))
    output.mkdir(exist_ok=False)
    rows = []
    lock = threading.Lock()
    done = threading.Event()
    start = time.monotonic()
    phase = ['before_configure']
    bus = socket.socket(socket.PF_CAN, socket.SOCK_RAW, socket.CAN_RAW)
    bus.setsockopt(socket.SOL_CAN_RAW, socket.CAN_RAW_FD_FRAMES, 1)
    bus.bind(('can0',))
    bus.settimeout(.05)
    log = (output / 'can.jsonl').open('x', buffering=1)

    def receive():
        while not done.is_set():
            try:
                packet = bus.recv(72)
            except socket.timeout:
                continue
            can_id, size = struct.unpack_from('=IB', packet)
            data = packet[8:8+size]
            row = {'t': time.monotonic()-start, 'phase': phase[0], 'id': can_id, 'data': data.hex()}
            if 17<=can_id<=24 and size==8:
                row.update(classify_feedback(can_id,data))
            elif 1<=can_id<=8 and size==8 and data[:7]!=b'\xff'*7:
                row['command_q_rad'] = int.from_bytes(data[:2], 'big')*25/65535-12.5
            with lock:
                rows.append(row)
            log.write(json.dumps(row)+'\n')

    thread = threading.Thread(target=receive)
    thread.start()
    rclpy.init()
    node = rclpy.create_node('validate_stage3_recovery_startup')
    report = {'runtime': loaded, 'camera_mounted_reported': not args.camera_removed, 'activation_requested': False,
              'motion_trajectory_sent': False, 'automatic_disable': False,
              'hold_limits': {'max_startup_change_rad': .03, 'settled_span_rad': .01,
                              'mean_drift_rad': .003, 'max_feedback_age_sec': .2}}

    def snapshot():
        with lock:
            return list(rows)

    def call(kind, service, request=None):
        client = node.create_client(kind, '/controller_manager/'+service)
        assert client.wait_for_service(timeout_sec=5), service
        future = client.call_async(request or kind.Request())
        rclpy.spin_until_future_complete(node, future, timeout_sec=10)
        if not future.done() or future.result() is None:
            raise RuntimeError(service+' timeout; do not repeat activation')
        return future.result()

    def states():
        return {c.name:c.state.label for c in call(ListHardwareComponents,'list_hardware_components').component}

    def transition(label):
        request = SetHardwareComponentState.Request()
        request.name = 'openarm_right_hardware_interface'
        request.target_state.label = label
        result = call(SetHardwareComponentState,'set_hardware_component_state',request)
        if not result.ok or result.state.label!=label:
            raise RuntimeError('Hardware transition failed: '+str(result))

    try:
        assert states()=={'openarm_right_hardware_interface':'unconfigured','openarm_left_hardware_interface':'unconfigured'}
        assert not call(ListControllers,'list_controllers').controller
        phase[0]='configure_and_actual_target_sync'
        transition('inactive')
        time.sleep(.2)
        data = snapshot()
        actual = {i:next((r for r in reversed(data) if r['id']==17+i and 'actual_q_rad' in r),None) for i in range(7)}
        assert all(actual.values()), 'Incomplete feedback before enabling'
        assert all(time.monotonic()-start-r['t']<.2 and r['state_code']==0 for r in actual.values()), 'Feedback not fresh or motor already enabled'
        q = [actual[i]['actual_q_rad'] for i in range(7)]
        assert all(math.isfinite(v) for v in q)
        if args.reviewed_start:
            import sys
            sys.path.insert(0, str(root / 'src'))
            from controllers.serial_chain_kinematics import SerialChainKinematics
            reviewed = json.loads(args.reviewed_start.read_text())
            assert reviewed['model_collision_free'] and reviewed['model_checks'] >= 484
            assert time.time() - args.reviewed_start.stat().st_mtime < 120, 'Reviewed start expired'
            assert max(abs(a-b) for a,b in zip(q, reviewed['actual_start_rad'])) < .003
            kin = SerialChainKinematics.from_urdf_file(root / 'generated/v10_bimanual_stock_gravity.urdf', 'right')
            assert kin.within_limits(q, margin=.02)
            assert all(abs(q[i]) < .4 for i in (0, 1, 3)), 'Not near hanging posture'
            assert kin.forward(q)[2, 3] < .25, 'Not a reviewed low posture'
            report['reviewed_start_file'] = str(args.reviewed_start)
        else:
            assert all(abs(v)<bound for v,bound in zip(q,[.4,.4,.6,.4,1.5,.6,1.0])), 'Outside reviewed low-start posture; no enable sent'
        report['pre_enable_actual_rad']=q
        commands = {i:next((r for r in reversed(data) if r['id']==1+i and 'command_q_rad' in r),None) for i in range(7)}
        assert all(commands.values())
        assert all(abs(commands[i]['command_q_rad']-q[i])<=.001 for i in range(7)), 'Inactive target not synchronized to actual'
        # The unchanged driver writes its stock gripper hold in inactive state.
        # Permit only the exact observed zero-target packet, with disabled fresh feedback.
        gripper_commands=[r for r in data if r['id']==8]
        assert gripper_commands, 'Missing gripper commands'
        from analyze_mit_tracking_offline import decode_command
        decoded_grip=[decode_command(bytes.fromhex(r['data']),30,10) for r in gripper_commands]
        assert all(r['kp_code']==245 and r['kd_code']==1638 and r['v_code']==2047 and r['ff_code']==2047 for r in decoded_grip), 'Unexpected gripper gains/velocity/effort'
        assert all(-math.pi/3-.001 <= r['q'] <= .001 for r in decoded_grip), 'Gripper command outside reviewed startup neighborhood'
        gripper_feedback=[r for r in data if r['id']==24 and 'actual_q_rad' in r]
        assert gripper_feedback and all(r['state_code']==0 for r in gripper_feedback), 'Gripper not disabled'
        assert time.monotonic()-start-gripper_feedback[-1]['t']<.2, 'Stale gripper feedback'
        assert max(r['actual_q_rad'] for r in gripper_feedback)-min(r['actual_q_rad'] for r in gripper_feedback)<.001, 'Gripper moved before enabling'
        assert -math.pi/3-.001 <= gripper_feedback[-1]['actual_q_rad'] <= .001, 'Gripper outside mechanical travel'
        assert abs(decoded_grip[-1]['q']-gripper_feedback[-1]['actual_q_rad']) < .001, 'Gripper startup target differs from measured opening'
        report['pre_enable_gripper_rad']=gripper_feedback[-1]['actual_q_rad']
        report['inactive_gripper_packets']=sorted({r['data'] for r in gripper_commands})
        report['gripper_startup_policy']='measured_opening_full_mechanical_travel'
        phase[0]='activate_current_pose'
        report['activation_requested']=True
        transition('active')
        phase[0]='hold_observation'
        hold_start=time.monotonic()-start
        deadline=time.monotonic()+14
        while time.monotonic()<deadline:
            rclpy.spin_once(node,timeout_sec=.03)
            data=snapshot()
            grip=next((r for r in reversed(data) if r['id']==24 and 'actual_q_rad'in r),None)
            assert grip and time.monotonic()-start-grip['t']<=.2 and grip['state_code']==1, 'Gripper feedback/state changed'
            assert abs(grip['actual_q_rad']-report['pre_enable_gripper_rad'])<=.03, 'Gripper startup change exceeds reviewed neighborhood'
            for i in range(7):
                latest=next((r for r in reversed(data) if r['id']==17+i and 'actual_q_rad'in r),None)
                assert latest and time.monotonic()-start-latest['t']<=.2, 'Feedback lost after activation'
                assert latest['state_code']==1, 'Unexpected motor state after activation'
                assert abs(latest['actual_q_rad']-q[i])<=.03, 'Startup change exceeds reviewed envelope'
        data=snapshot()
        stats={}
        for i in range(7):
            samples=[r for r in data if r['id']==17+i and 'actual_q_rad'in r and r['t']>=hold_start+2]
            assert samples
            a=[r['actual_q_rad'] for r in samples if r['t']<=hold_start+4]
            b=[r['actual_q_rad'] for r in samples if r['t']>=hold_start+12]
            assert a and b
            values=[r['actual_q_rad'] for r in samples]
            stats[str(i+1)]={'span_rad':max(values)-min(values),'mean_drift_rad':sum(b)/len(b)-sum(a)/len(a),
                             'end_mean_rad':sum(b)/len(b),'samples':len(samples)}
        report['joint_statistics']=stats
        report['hold_feedback_gate_passed']=all(s['span_rad']<=.01 and abs(s['mean_drift_rad'])<=.003 for s in stats.values())
        report['final_states']=states()
        assert report['final_states']=={'openarm_right_hardware_interface':'active','openarm_left_hardware_interface':'unconfigured'}
        report['physical_stability_confirmed']=False
        report['candidate']='original_J2_Kp66_rollback'
        report['camera_mounted_reported']=None
        report['note']='Driver remains active holding its target. Stock gripper enabled by hardware activation; no task trajectory executed.'
    except Exception as error:
        report.update(error=str(error),hold_feedback_gate_passed=False,
                      note='No automatic retry, disable or target reset. Inspect current state before another transition.')
        raise
    finally:
        done.set()
        thread.join(timeout=1)
        bus.close()
        log.close()
        (output/'result.json').write_text(json.dumps(report,indent=2))
        node.destroy_node()
        rclpy.shutdown()
        print(json.dumps(report,indent=2))
        print(str(output))


if __name__=='__main__':
    main()
