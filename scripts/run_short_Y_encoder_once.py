#!/usr/bin/env python3
"""One fixed A precondition/baseline; starting differences are recorded for comparability; no automatic return, retry or gain change."""
import argparse
import hashlib
import json
from pathlib import Path
import socket
import struct
import threading
import time
import sys
import numpy as np
from analyze_mit_tracking_offline import decode_command, decode_feedback
from evaluate_mit_fixed_trial import encoding_profile
from position_code_math import intended_position_code, stable_position_command
from prepare_mit_a_reentry import time_law
from mit_operating_monitor import OperatingPolicy
from mit_reviewed_speed_policy import ReviewedSpeedMonitor
from mit_position_window_review import save_event
from fixed_mit_trial import sample_reference
from short_Y_phase_services import Services

ROOT=Path(__file__).resolve().parents[1]


def guard(actual, command, plan, lower, upper):
    q=np.array([x['q'] for x in actual]); ref=np.array([x['q'] for x in command])
    if any(x['state']!=1 for x in actual): raise RuntimeError('Motor not enabled or faulted')
    if np.any(q<lower) or np.any(q>upper): raise RuntimeError('Actual hard joint limit violation')
    if np.max(abs(q-ref))>.06: raise RuntimeError('Reference error exceeds proposed 0.06 rad gate')
    if max(abs(x['v']) for x in actual)>.35: raise RuntimeError('Reported velocity exceeds reviewed 0.35 rad/s immediate gate')
    if [x['kp_code'] for x in command]!=plan['expected_kp_codes'] or [x['kd_code'] for x in command]!=plan['expected_kd_codes']:
        raise RuntimeError('Unexpected gain change')
    if any(x['v_code']!=2047 for x in command): raise RuntimeError('Velocity-target policy changed')
    path=np.array([plan['reference_lower_rad'],plan['reference_upper_rad']])
    if np.any(ref<path.min(axis=0)-.0004) or np.any(ref>path.max(axis=0)+.0004):
        raise RuntimeError('Reference outside reviewed corridor')
    if np.any(q<path.min(axis=0)-.06) or np.any(q>path.max(axis=0)+.06):
        raise RuntimeError('Actual outside reviewed joint corridor')
    return q,ref


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--plan',type=Path,required=True)
    p.add_argument('--approved-sha256',required=True)
    p.add_argument('--ranges',type=Path,required=True)
    p.add_argument('--output-dir',type=Path,required=True)
    p.add_argument('--execute',action='store_true')
    args=p.parse_args()
    if not args.execute: p.error('Requires operator confirmation and --execute')
    raw=args.plan.read_bytes()
    if hashlib.sha256(raw).hexdigest()!=args.approved_sha256: p.error('Plan differs from approved hash')
    plan=json.loads(raw); manifest=json.loads(Path(plan['deployment_manifest']).read_text())
    assert hashlib.sha256(Path(__file__).read_bytes()).hexdigest()==plan['executor_sha256'],'Executor changed after review'
    assert plan['offline_only'] and not plan['execution_allowed'] and plan['gravity_no_clipping_model']
    assert plan['trajectory_name']=='short_Y_encoder' and plan['single_trial_only'] and plan['monitor_revision']=='v2'
    trajectory=json.loads((ROOT/plan['trajectory_a_source']).read_text())
    assert trajectory['name']=='short_Y_encoder_diagnostic' and trajectory['duration_sec']==104.
    assert plan['duration_sec']==104. and plan['same_reference_hold_diagnostic']
    assert plan['expected_kp_codes']==[540,540,495,475,108,163,108]
    assert plan['expected_kd_codes']==[2293,2129,1638,1474,655,573,491]
    assert plan['z_metric_policy']=={'five_mm_is_task_review_only':True,'scope':'fixed_A_obstacle_free_air_only'}
    assert plan['operating_policy']==OperatingPolicy(reported_speed_stop_rad_s=.35).to_dict()
    assert plan['sustained_speed_policy']=={'limit_rad_s':.25,'duration_sec':.03}
    for path,digest in plan['additional_artifacts_sha256'].items():
        assert hashlib.sha256((ROOT/path).read_bytes()).hexdigest()==digest,path
    assert hashlib.sha256((ROOT/'generated/v10_bimanual_stock_gravity.urdf').read_bytes()).hexdigest()==plan['urdf_sha256']
    assert hashlib.sha256(Path(manifest['library']).read_bytes()).hexdigest()==manifest['library_sha256']
    for row in manifest['source_files']:
        assert hashlib.sha256((Path(manifest['workspace'])/row['path']).read_bytes()).hexdigest()==row['sha256']
    assert hashlib.sha256(Path(manifest['config']).read_bytes()).hexdigest()==manifest['config_sha256']
    assert hashlib.sha256((ROOT/plan['trajectory_a_source']).read_bytes()).hexdigest()==plan['trajectory_a_sha256']
    loaded=[]
    for maps in Path('/proc').glob('[0-9]*/maps'):
        try:
            if manifest['library'] in maps.read_text(): loaded.append(maps.parent.name)
        except (OSError,ProcessLookupError): pass
    assert len(loaded)==1,'Reviewed library not uniquely loaded'
    ranges=encoding_profile(json.loads(args.ranges.read_text())); ranges[8]=(30,10)
    sys.path.insert(0,str(ROOT/'src'))
    from controllers.serial_chain_kinematics import SerialChainKinematics
    kin=SerialChainKinematics.from_urdf_file(ROOT/'generated/v10_bimanual_stock_gravity.urdf','right')
    import rclpy
    from std_msgs.msg import Float64MultiArray
    args.output_dir.mkdir(exist_ok=False)
    latest={}; lock=threading.Lock(); stop=threading.Event(); phase=['preflight']; errors=[]
    trace=(args.output_dir/'raw_can.jsonl').open('x',buffering=1)
    monitor_events=(args.output_dir/'monitor_events.jsonl').open('x',buffering=1)
    checks=(args.output_dir/'checks.jsonl').open('x',buffering=1)
    event_lock=threading.Lock(); monitor=ReviewedSpeedMonitor(); decision_counts={}; last_check=[None]
    def context(state,now):
        return {kind:{str(j):dict(t=value[0],row_index=value[2],age_sec=now-value[0],**value[1])
                     for (k,j),value in state.items() if k==kind}
                for kind in ('command','actual')}
    def emit(event):
        with event_lock:
            save_event(monitor_events,event)
            if 'decision' in event:
                key=event['decision']; decision_counts[key]=decision_counts.get(key,0)+1
    def listen():
        row_index=0
        try:
            with socket.socket(socket.PF_CAN,socket.SOCK_RAW,socket.CAN_RAW) as bus:
                bus.setsockopt(socket.SOL_CAN_RAW,socket.CAN_RAW_FD_FRAMES,1)
                bus.setsockopt(socket.SOL_SOCKET,socket.SO_RCVBUF,4*1024*1024)
                bus.setsockopt(socket.SOL_SOCKET,40,1)
                bus.bind(('can0',)); bus.settimeout(.05)
                while not stop.is_set():
                    try: packet,anc,flags,_=bus.recvmsg(72,128)
                    except socket.timeout: continue
                    if flags & (socket.MSG_TRUNC|socket.MSG_CTRUNC): raise RuntimeError('Observer truncated data')
                    if any(level==socket.SOL_SOCKET and kind==40 and struct.unpack('=I',value[:4])[0] for level,kind,value in anc):
                        raise RuntimeError('Observer receive overflow')
                    ident,size=struct.unpack_from('=IB',packet); data=packet[8:8+size]; now=time.monotonic()
                    trace.write(json.dumps(dict(t=now,wall_ns=time.time_ns(),phase=phase[0],bus='can0',id=ident,data=data.hex()))+'\n')
                    if ident & 0xe0000000: raise RuntimeError('Unexpected CAN error/extended frame')
                    decoded=None
                    if len(data)==8 and 1<=ident<=8:
                        if data[:7]==b'\xff'*7: raise RuntimeError('Unexpected special motor command')
                        decoded=('command',ident,decode_command(data,*ranges[ident]))
                    elif len(data)==8 and 17<=ident<=24:
                        j=ident-16
                        if data[0]==j and data[1]==0 and data[2] in (0x33,0x55): continue
                        decoded=('actual',j,decode_feedback(data,*ranges[j],j))
                    if decoded:
                        with lock:
                            latest[decoded[:2]]=(now,decoded[2],row_index)
                            state=dict(latest)
                        if decoded[0]=='actual' and decoded[1]<=7:
                            value=decoded[2]
                            event=monitor.observe(decoded[1],now,value['q'],value['v'],value['state'],phase[0],row_index)
                            if event['decision'] not in ('within_operating_policy','warmup'):
                                event.update(t=now,context=context(state,now))
                                emit(event)  # Persist complete inputs before the publication-loop decision.
                            if event['decision']=='halt' and not errors:
                                errors.append(f"J{decoded[1]}: {event['reason']}")
                    row_index+=1
        except Exception as e: errors.append(str(e))
    rclpy.init(); node=rclpy.create_node('fixed_mit_A_baseline_once')
    pub=node.create_publisher(Float64MultiArray,'/right_forward_position_controller/commands',1)
    thread=threading.Thread(target=listen,daemon=True); thread.start()
    events=[]; readings=[]; result=dict(completed=False,fault=None,approved_plan_sha256=args.approved_sha256,
        automatic_return=False,automatic_retry=False,gain_change=False,z_metric_policy=plan['z_metric_policy'],
        stop_semantics='Publication stops; the driver retains last target. Not an immediate physical stop. Use onsite stop/support procedure.')
    gripper_start=None
    task_origin_z=[None];task_z_reviewed_phases=set()
    def check():
        with lock: state=dict(latest)
        now=time.monotonic()
        snapshot=dict(t=now,phase=phase[0],context=context(state,now))
        last_check[0]=snapshot
        save_event(checks,snapshot)  # Complete check inputs survive every later guard failure.
        if errors: raise RuntimeError(errors[0])
        keys=[(kind,j) for kind in ('command','actual') for j in range(1,9)]
        if any(k not in state or now-state[k][0]>.10 for k in keys): raise RuntimeError('Missing/stale seven-axis or gripper data')
        q,ref=guard([state[('actual',j)][1] for j in range(1,8)],
                    [state[('command',j)][1] for j in range(1,8)],plan,kin.lower_bounds,kin.upper_bounds)
        grip=state[('actual',8)][1]
        if grip['state']!=1 or gripper_start is not None and abs(grip['q']-gripper_start)>.08:
            raise RuntimeError('Gripper state/holding changed')
        xyz=kin.forward(q)[:3,3]
        if task_origin_z[0] is None: task_origin_z[0]=float(xyz[2])
        if xyz[2]<task_origin_z[0]-.005 and phase[0] not in task_z_reviewed_phases:
            task_z_reviewed_phases.add(phase[0])
            emit(dict(t=now,phase=phase[0],kind='task_Z_deviation_review',
                      actual_model_z_delta_mm=float((xyz[2]-task_origin_z[0])*1000),
                      decision='task_metric_only',physical_TCP_accuracy_verified=False))
        readings.append(dict(t=now,phase=phase[0],actual_rad=q.tolist(),reference_rad=ref.tolist(),model_xyz_m=xyz.tolist(),
                             feedback_receive_times=[state[('actual',j)][0] for j in range(1,8)],
                             command_receive_times=[state[('command',j)][0] for j in range(1,8)]))
        return q,ref,grip['q']
    def set_phase(label):
        phase[0]=label; events.append(dict(t=time.monotonic(),phase=label))
    services=Services(plan,args.output_dir,int(loaded[0]))
    try:
        services.start_camera()
        time.sleep(.5); q,ref,gripper_start=check()
        assert node.count_subscribers('/right_forward_position_controller/commands')==1
        assert node.count_publishers('/right_forward_position_controller/commands')==1
        hold_start_actual=q.copy()
        actual_start_difference=q-np.asarray(plan['start_actual_rad'])
        error_difference=(ref-q)-np.asarray(plan['initial_reference_error_rad'])
        result['observed_initial_actual_rad']=q.tolist()
        result['observed_initial_error_rad']=(ref-q).tolist()
        result['start_comparability_review']=bool(max(abs(actual_start_difference))>.003 or max(abs(error_difference))>.003)
        if result['start_comparability_review']:
            emit(dict(t=time.monotonic(),kind='initial_condition_review',actual_difference_rad=actual_start_difference.tolist(),
                      initial_error_difference_rad=error_difference.tolist(),threshold_rad=.003,
                      decision='record_review',note='Not an automatic safety rejection; unchanged operating guards still apply'))
        assert [intended_position_code(float(x)) for x in ref]==plan['start_codes'],'Reference differs; no reset allowed'
        expected_error=np.asarray(plan['initial_reference_error_rad'])
        # Existing static error is preserved and recorded; global 0.06 rad tracking gate remains.
        began=time.monotonic(); previous=began; current_phase=None
        phase_endpoints={}
        for row in trajectory['samples']:
            if row['phase'].endswith('_hold') and row['phase'] not in phase_endpoints:
                phase_endpoints[row['phase']]=[intended_position_code(float(x)) for x in row['q']]
        phase_endpoints['initial_hold']=plan['start_codes']
        while True:
            now=time.monotonic()
            if now-previous>.06: raise RuntimeError('Publisher scheduling gap >60 ms')
            previous=now
            elapsed=min(now-began,plan['duration_sec'])
            target,label=sample_reference(trajectory,elapsed)
            changed=label!=current_phase
            if changed:
                set_phase(label); current_phase=label
            q,ref,_=check()
            services.tick(label)
            if label=='initial_hold':
                if max(abs(q-hold_start_actual))>.003:
                    raise RuntimeError('Initial actual position changed; trial not comparable')
                if [intended_position_code(float(x)) for x in ref]!=plan['start_codes']:
                    raise RuntimeError('Initial retained reference changed; no reset permitted')
            if time.monotonic()-previous>.06:
                raise RuntimeError('Check/logging latency >60 ms before publication')
            message=Float64MultiArray(); message.data=[stable_position_command(float(x)) for x in target]
            pub.publish(message); rclpy.spin_once(node,timeout_sec=0)
            if changed and label in phase_endpoints:
                deadline=time.monotonic()+.3
                while True:
                    _,observed,_=check()
                    if [intended_position_code(float(x)) for x in observed]==phase_endpoints[label]:break
                    if time.monotonic()>deadline:raise RuntimeError('Phase endpoint CAN codes not confirmed')
                    time.sleep(.01)
            if now-began>=plan['duration_sec']:break
            time.sleep(.02)
        node.destroy_publisher(pub);pub=None
        check()
        services.finish()
        result['completed']=True
    except (Exception,KeyboardInterrupt) as e:
        result['fault']=f'{type(e).__name__}: {e}'
        emit(dict(t=time.monotonic(),kind='check_failure',fault=str(e),check=last_check[0]))
        if pub is not None: node.destroy_publisher(pub); pub=None
        services.close()
        # Continue recording after publication ends; this is observation, not a stop command.
        set_phase('aborted_hold')
        until=time.monotonic()+12
        while time.monotonic()<until:
            with lock: state=dict(latest)
            now=time.monotonic()
            keys=[('actual',j) for j in range(1,8)]
            if all(k in state and now-state[k][0]<=.10 for k in keys):
                q=np.array([state[k][1]['q'] for k in keys])
                readings.append(dict(t=now,phase='aborted_hold',actual_rad=q.tolist(),
                    model_xyz_m=kin.forward(q)[:3,3].tolist(),
                    motor_states=[state[k][1]['state'] for k in keys]))
            time.sleep(.02)
    finally:
        services.close()
        if pub is not None: node.destroy_publisher(pub)
        stop.set(); thread.join(1); trace.close(); monitor_events.close(); checks.close()
        result.update(trajectory_name='short_Y_encoder',trial_role=plan['trial_role'],trial_id=plan['trial_id'],conditions=plan['conditions'],operating_policy=plan['operating_policy'],sustained_speed_policy=plan['sustained_speed_policy'],recorded_monitor_decision_counts=decision_counts,events=events,readings=readings,raw_can_sha256=hashlib.sha256((args.output_dir/'raw_can.jsonl').read_bytes()).hexdigest())
        (args.output_dir/'execution.json').write_text(json.dumps(result,indent=2))
        node.destroy_node(); rclpy.shutdown()
        print(json.dumps({k:v for k,v in result.items() if k not in ('readings',)},indent=2))
    return 0 if result['completed'] else 1


if __name__=='__main__': raise SystemExit(main())
