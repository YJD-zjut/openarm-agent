#!/usr/bin/env python3
"""Supervise one approved factory playback and record CAN; never send raw CAN."""
import hashlib
import argparse
import json
from pathlib import Path
import signal
import socket
import struct
import subprocess
import sys
import threading
import time

import rclpy
from controller_manager_msgs.srv import ListControllers, ListHardwareComponents

ROOT = Path(__file__).resolve().parents[1]
REVIEW = ROOT / 'logs/vendor_short_side_review_20261023_144344'
PAYLOAD_SHA = '80ba5ee29feadf414ce4bb7a97bf680591e88de15edd4a29f25ed1f504f7d3be'


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--j1-comparison-review', type=Path)
    parser.add_argument('--baseline-restore-review', type=Path)
    parser.add_argument('--nocamera-j2-review', type=Path)
    parser.add_argument('--payload-sha')
    args = parser.parse_args()
    assert sum(bool(x) for x in [args.j1_comparison_review,args.baseline_restore_review,args.nocamera_j2_review]) <= 1
    reuse = args.j1_comparison_review or args.baseline_restore_review or args.nocamera_j2_review
    review = reuse.resolve() if reuse else REVIEW
    checksum = args.payload_sha if reuse else PAYLOAD_SHA
    assert review.parent == ROOT / 'logs'
    payload = review / 'vendor_playback_review.json'
    assert hashlib.sha256(payload.read_bytes()).hexdigest() == checksum
    plan = json.loads((review / 'plan_review.json').read_text())
    axis = plan.get('moving_joint_index', 1)
    if args.j1_comparison_review:
        assert review.name.startswith('vendor_j1_load_compare_review_') and axis == 0
    if args.nocamera_j2_review:
        assert review.name.startswith('vendor_nocamera_j2_review_') and axis == 1
        assert plan['no_camera_j2_repeat'] and checksum == PAYLOAD_SHA
    assert plan['duration_sec'] == 6 and plan['collision_free_in_current_model']
    command_start = plan.get('command_start_rad', plan['actual_start_rad'])
    if args.baseline_restore_review:
        assert review.name.startswith('vendor_nocamera_reset_') and plan['baseline_restore_only']
        expected = json.loads((REVIEW / 'plan_review.json').read_text())['actual_start_rad']
        assert plan['goal_rad'] == expected
        assert max(abs(a-b) for a,b in zip(expected,command_start)) <= .081
    else:
        assert all(abs((plan['goal_rad'][i]-command_start[i])-(.08 if i==axis else 0)) < 1e-9 for i in range(7))
    direction = 1 if plan['goal_rad'][axis] > command_start[axis] else -1
    manifest = json.loads((ROOT / 'generated/vendor_adapter_staging_20261023_guarded/manifest.json').read_text())
    assert hashlib.sha256(Path(manifest['library']).read_bytes()).hexdigest() == manifest['library_sha256']
    out = ROOT / ('logs/vendor_side_once_' + time.strftime('%Y%m%d_%H%M%S'))
    out.mkdir(exist_ok=False)
    rows, events = [], []
    lock = threading.Lock()
    stop = threading.Event()
    begin = time.monotonic()
    phase = ['preflight']
    bus = socket.socket(socket.PF_CAN, socket.SOCK_RAW, socket.CAN_RAW)
    bus.setsockopt(socket.SOL_CAN_RAW, socket.CAN_RAW_FD_FRAMES, 1)
    bus.bind(('can0',))
    bus.settimeout(.05)
    rawlog = (out / 'can.jsonl').open('x', buffering=1)

    def receive():
        while not stop.is_set():
            try:
                frame = bus.recv(72)
            except socket.timeout:
                continue
            can_id, length = struct.unpack_from('=IB', frame)
            data = frame[8:8+length]
            row = {'t': time.monotonic()-begin, 'phase': phase[0], 'id': can_id, 'data': data.hex()}
            if 17 <= can_id <= 24 and length == 8:
                row['actual_q_rad'] = int.from_bytes(data[1:3], 'big') * 25 / 65535 - 12.5
            elif 1 <= can_id <= 8 and length == 8 and data[:7] != b'\xff'*7:
                row['command_q_rad'] = int.from_bytes(data[:2], 'big') * 25 / 65535 - 12.5
            with lock:
                rows.append(row)
            rawlog.write(json.dumps(row)+'\n')

    def snapshot():
        with lock:
            return list(rows)

    def event(name, **kwargs):
        events.append({'t': time.monotonic()-begin, 'name': name, **kwargs})

    def check_feedback(allow_motion):
        data = snapshot()
        now = time.monotonic()-begin
        for i in range(7):
            values = [r for r in data if r['id']==17+i and 'actual_q_rad' in r]
            if not values or now-values[-1]['t'] > .2:
                raise RuntimeError('Missing/old feedback for joint '+str(i+1))
            q = values[-1]['actual_q_rad']
            lower = plan['actual_start_rad'][i]
            upper = plan['goal_rad'][i] if allow_motion else lower
            margin = .02 if allow_motion else .003
            if not min(lower,upper)-margin <= q <= max(lower,upper)+margin:
                raise RuntimeError('Actual joint outside reviewed envelope: '+str(i+1))
            if i==axis and direction*(q-lower) < -.003:
                raise RuntimeError('Moving joint reversed beyond 0.003rad')
            commands = [r for r in data if r['id']==1+i and 'command_q_rad' in r]
            if not commands or now-commands[-1]['t'] > .2:
                raise RuntimeError('Missing command observation for joint '+str(i+1))
            command_lower = command_start[i]
            command_upper = plan['goal_rad'][i] if allow_motion else command_lower
            if not min(command_lower,command_upper)-.0008 <= commands[-1]['command_q_rad'] <= max(command_lower,command_upper)+.0008:
                raise RuntimeError('Command outside approved range: '+str(i+1))

    worker = threading.Thread(target=receive)
    worker.start()
    rclpy.init()
    node = rclpy.create_node('supervise_factory_side_once')
    player = None
    report = {'payload_sha256': checksum, 'review': str(review), 'moving_joint_index': axis, 'motion_started': False, 'events': events,
              'automatic_return': False, 'automatic_disable': False}

    def call(kind, service):
        client = node.create_client(kind, '/controller_manager/'+service)
        assert client.wait_for_service(timeout_sec=5)
        future = client.call_async(kind.Request())
        rclpy.spin_until_future_complete(node, future, timeout_sec=5)
        assert future.done() and future.result() is not None
        return future.result()

    try:
        states = {h.name:h.state.label for h in call(ListHardwareComponents, 'list_hardware_components').component}
        assert states == {'openarm_right_hardware_interface':'active','openarm_left_hardware_interface':'unconfigured'}
        controllers = call(ListControllers, 'list_controllers').controller
        if reuse:
            assert len(controllers)==1 and controllers[0].name=='right_forward_position_controller' and controllers[0].state=='active'
        else:
            assert not controllers
        time.sleep(.5)
        check_feedback(False)
        phase[0] = 'controller_activation_hold_check'
        if not reuse:
            event('activate_factory_forward_controller')
            subprocess.run(['ros2','run','controller_manager','spawner','right_forward_position_controller'],
                           check=True, timeout=20, stdout=(out/'controller.log').open('x'), stderr=subprocess.STDOUT)
        else:
            event('reuse_active_factory_forward_controller')
        for _ in range(20):
            time.sleep(.05)
            check_feedback(False)
        controllers = call(ListControllers, 'list_controllers').controller
        assert len(controllers)==1 and controllers[0].name=='right_forward_position_controller' and controllers[0].state=='active'
        player_path = ROOT / 'generated/vendor_startup_adapter_20261023/src/openarm_teleop/script/play_joint_trajectory.py'
        original = ROOT / 'generated/vendor_new_source_20261022/src/openarm_teleop/script/play_joint_trajectory.py'
        assert player_path.read_bytes()==original.read_bytes()
        phase[0] = 'factory_player_wait_and_single_path'
        event('factory_player_started')
        player_log = (out/'factory_player.log').open('x')
        player = subprocess.Popen([sys.executable,str(player_path),'--input',str(payload),
                                   '--speed','1','--settle-time','1'], stdout=player_log, stderr=subprocess.STDOUT)
        # Factory code waits for two absent gripper servers (5s each) before playback.
        deadline = time.monotonic()+35
        motion_start = None
        endpoint_seen = None
        while time.monotonic() < deadline:
            time.sleep(.02)
            check_feedback(True)
            if player.poll() is not None:
                raise RuntimeError('Factory player exited before observation ended')
            data = snapshot()
            commands = [r for r in data if r['id']==1+axis and 'command_q_rad' in r]
            current = commands[-1]
            if motion_start is None and direction*(current['command_q_rad']-command_start[axis]) > .0008:
                motion_start=current['t']
                report['motion_started']=True
                event('motion_observed_on_can')
            if motion_start is not None and endpoint_seen is None and abs(current['command_q_rad']-plan['goal_rad'][axis]) <= .0004:
                endpoint_seen=current['t']
                phase[0]='independent_endpoint_observation'
                event('endpoint_command_seen')
            if endpoint_seen is not None and time.monotonic()-begin-endpoint_seen >= 12:
                break
        else:
            raise RuntimeError('Motion/endpoint observation timed out')
        report['endpoint_command_observation_start']=endpoint_seen
        report['observation_completed']=True
        report['note']='Stopping only factory publisher; active hardware retains its last reference.'
    except Exception as error:
        report['error']=str(error)
        report['observation_completed']=False
        report['note']='No return or disable. Publisher is stopped; last hardware target may still be tracked.'
        raise
    finally:
        if player is not None and player.poll() is None:
            player.send_signal(signal.SIGINT)
            try:
                player.wait(timeout=3)
            except subprocess.TimeoutExpired:
                player.terminate()
                player.wait(timeout=3)
            player_log.close()
        stop.set()
        worker.join(timeout=1)
        bus.close()
        rawlog.close()
        (out/'result.json').write_text(json.dumps(report,indent=2))
        node.destroy_node()
        rclpy.shutdown()
        print(json.dumps(report,indent=2))
        print(str(out))


if __name__=='__main__':
    main()
