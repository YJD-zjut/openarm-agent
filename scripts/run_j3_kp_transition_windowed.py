#!/usr/bin/env python3
"""One monitored 66/80 gain request. Never publishes position or raw CAN frames."""
import argparse
import hashlib
import json
import math
import sys
from pathlib import Path
import socket
import struct
import threading
import time
from collections import deque
from gain_timestamp_pairing_j3 import review_gain_pairing
from gain_quiet_window import GainQuietWindow
from analyze_mit_tracking_offline import decode_command, decode_feedback
from evaluate_mit_fixed_trial import encoding_profile

ROOT=Path(__file__).resolve().parents[1]


def validate_snapshot(state, now, expected_position_codes, target=None):
    from position_code_math import intended_position_code
    for kind in ('actual','command'):
        for j in range(1,9):
            if (kind,j) not in state or not 0<=now-state[(kind,j)][0]<=.025:
                raise RuntimeError('Missing/stale arm or gripper telemetry')
    commands=[state[('command',j)][1] for j in range(1,8)]
    actual=[state[('actual',j)][1] for j in range(1,8)]
    if any(state[('actual',j)][1]['state']!=1 for j in range(1,9)):
        raise RuntimeError('Motor state changed')
    codes=[intended_position_code(x['q']) for x in commands]+[intended_position_code(state[('command',8)][1]['q'])]
    if expected_position_codes is not None and codes!=expected_position_codes:
        raise RuntimeError('Position reference changed during gain-only operation')
    kp=[540,540,495,475,108,163,108];kd=[2293,2129,1638,1474,655,573,491]
    for i,(c,a) in enumerate(zip(commands,actual)):
        if c['kd_code']!=kd[i] or c['v_code']!=2047:
            raise RuntimeError('Kd or velocity-target changed')
        if (i!=2 and c['kp_code']!=kp[i]) or (i==2 and not 495<=c['kp_code']<=655):
            raise RuntimeError('Gain outside reviewed single-candidate envelope')
        if not all(math.isfinite(a[k]) for k in ('q','v')):raise RuntimeError('Nonfinite actual state')
        if abs(c['q']-a['q'])>(.02 if i==2 else .06) or abs(a['v'])>.10:
            raise RuntimeError('Gain transition holding interlock not satisfied')
    return codes,commands[2]['kp_code']


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--target',type=float,choices=[60.5,80.],required=True)
    p.add_argument('--manifest',type=Path,required=True)
    p.add_argument('--ranges',type=Path,required=True)
    p.add_argument('--output-dir',type=Path,required=True)
    p.add_argument('--execute',action='store_true');a=p.parse_args()
    if not a.execute:p.error('Explicit --execute required')
    m=json.loads(a.manifest.read_text());assert m.get('interface_revision') == 3, 'Requires revised native J3 quiet policy';assert m['interface_kind']=='right_J2_J3_single_Kp_candidates'
    sha=lambda path:hashlib.sha256(Path(path).read_bytes()).hexdigest()
    assert sha(m['library'])==m['library_sha256'] and sha(m['config'])==m['config_sha256']
    assert sha(m['gravity_model'])==m['gravity_model_sha256']
    for row in m['source_files']:assert sha(Path(m['workspace'])/row['path'])==row['sha256']
    loaded=[]
    for maps in Path('/proc').glob('[0-9]*/maps'):
        try:
            if m['library'] in maps.read_text():loaded.append(maps.parent.name)
        except OSError:pass
    assert len(loaded)==1,'Expected isolated driver not uniquely loaded'
    ranges=encoding_profile(json.loads(a.ranges.read_text()));ranges[8]=(30,10)
    sys.path.insert(0,str(ROOT/'src'))
    from controllers.serial_chain_kinematics import SerialChainKinematics
    kin=SerialChainKinematics.from_urdf_file(m['gravity_model'],'right')
    import rclpy
    from std_msgs.msg import Float64MultiArray
    from control_msgs.msg import DynamicJointState
    rclpy.init();node=rclpy.create_node('single_j3_kp_transition')
    topic='/right_j3_kp_controller/commands';pub=node.create_publisher(Float64MultiArray,topic,1)
    native={};latest={};gain_history=deque(maxlen=2000);lock=threading.Lock();done=threading.Event();errors=[];phase=['preflight']
    a.output_dir.mkdir(exist_ok=False);log=(a.output_dir/'raw_can.jsonl').open('x',buffering=1)
    checks=(a.output_dir/'checks.jsonl').open('x',buffering=1)
    def dynamic(msg):
        for joint,values in zip(msg.joint_names,msg.interface_values):
            if joint=='openarm_right_joint3':
                native.update(t=time.monotonic(),source_ros_ns=msg.header.stamp.sec*1_000_000_000+msg.header.stamp.nanosec,values=dict(zip(values.interface_names,values.values)))
    sub=node.create_subscription(DynamicJointState,'/dynamic_joint_states',dynamic,1)
    quiet = GainQuietWindow()
    def receive():
        try:
            with socket.socket(socket.PF_CAN,socket.SOCK_RAW,socket.CAN_RAW) as bus:
                bus.setsockopt(socket.SOL_CAN_RAW,socket.CAN_RAW_FD_FRAMES,1)
                bus.setsockopt(socket.SOL_SOCKET,socket.SO_RCVBUF,4*1024*1024)
                bus.setsockopt(socket.SOL_SOCKET,40,1)  # SO_RXQ_OVFL
                bus.bind(('can0',));bus.settimeout(.05)
                while not done.is_set():
                    try:packet,anc,flags,_=bus.recvmsg(72,128)
                    except socket.timeout:continue
                    if flags & (socket.MSG_TRUNC|socket.MSG_CTRUNC):raise RuntimeError('Truncated CAN receive')
                    for level,kind,data in anc:
                        if level==socket.SOL_SOCKET and kind==40 and int.from_bytes(data[:4],'little'):
                            raise RuntimeError('CAN receiver dropped frames')
                    ident,size=struct.unpack_from('=IB',packet);data=packet[8:8+size];now=time.monotonic()
                    if ident & 0xe0000000:raise RuntimeError('CAN error/flag frame')
                    wall_ns=time.time_ns()
                    log.write(json.dumps(dict(t=now,wall_ns=wall_ns,bus='can0',phase=phase[0],id=ident,data=data.hex()))+'\n')
                    if len(data)!=8:continue
                    if 1<=ident<=8 and data[:7]!=b'\xff'*7:
                        key=('command',ident);value=decode_command(data,*ranges[ident])
                    elif 17<=ident<=24 and data[0]&15==ident-16:
                        j=ident-16;key=('actual',j);value=decode_feedback(data,*ranges[j],j)
                        if j <= 7: quiet.update(j, now, value['q'], value['v'])
                    else:continue
                    with lock:
                        latest[key]=(now,value)
                        if key==('command',3):gain_history.append((wall_ns,value['kp_code']))
        except Exception as e:errors.append(str(e))
    thread=threading.Thread(target=receive);thread.start()
    result=dict(completed=False,target=a.target,position_commands_sent=False,automatic_disable=False,
                cancel_semantics='Invalid gain request latches the native ramp; retains last finite gain and position target. Not immediate physical stopping.')
    started_request=False;request_time=[None]
    def check(expected):
        rclpy.spin_once(node,timeout_sec=0)
        with lock:state=dict(latest);history=list(gain_history)
        now=time.monotonic()
        checks.write(json.dumps(dict(t=now,phase=phase[0],native=native,telemetry={f'{k[0]}{k[1]}':dict(received=v[0],**v[1]) for k,v in state.items()}))+'\n')
        if errors:raise RuntimeError(errors[0])
        if node.count_publishers(topic)!=1 or node.count_subscribers(topic)!=1:
            raise RuntimeError('Gain controller connection/unique writer check failed')
        codes,kp=validate_snapshot(state,now,expected)
        if not kin.within_limits([state[('actual',j)][1]['q'] for j in range(1,8)]):
            raise RuntimeError('Actual hard joint limit violated')
        if now-native.get('t',0)>.10:raise RuntimeError('Native gain telemetry missing/stale')
        values=native['values']
        applied=values.get('mit_kp_applied',float('nan'))
        now_ros_ns=node.get_clock().now().nanoseconds
        if abs(now_ros_ns-time.time_ns())>50_000_000:
            raise RuntimeError('ROS and CAN wall clocks are not aligned')
        paired=review_gain_pairing(native.get('source_ros_ns',0),now_ros_ns,applied,history)
        checks.write(json.dumps(dict(t=now,kind='source_timestamp_gain_pairing',review=paired))+'\n')
        recovery_grace=(a.target==60.5 and (phase[0]=='preflight' or
            phase[0]=='gain_transition' and request_time[0] is not None and now-request_time[0]<=.1))
        if values.get('mit_kp_transition_status',-2)<0 and not recovery_grace:
            raise RuntimeError('Native gain interlock latched')
        return codes,kp,values
    try:
        until=time.monotonic()+3
        while time.monotonic()<until:rclpy.spin_once(node,timeout_sec=.02)
        codes,_,_=check(None);until=time.monotonic()+3
        while time.monotonic()<until:check(codes);time.sleep(.02)
        phase[0]='gain_transition';started_request=True;request_time[0]=time.monotonic()
        pub.publish(Float64MultiArray(data=[a.target]));deadline=time.monotonic()+12
        target_code=495 if a.target==60.5 else 655
        while True:
            _,kp,values=check(codes)
            if kp==target_code and abs(values.get('mit_kp_applied',-1)-a.target)<1e-8 and values.get('mit_kp_transition_status')==0:break
            if time.monotonic()>deadline:raise RuntimeError('Gain target not reached within12s')
            time.sleep(.02)
        phase[0]='gain_hold';until=time.monotonic()+12
        while time.monotonic()<until:
            _,kp,values=check(codes)
            if kp!=target_code or abs(values.get('mit_kp_applied',-1)-a.target)>1e-8:raise RuntimeError('Gain changed during hold')
            time.sleep(.02)
        result['completed']=True
    except (Exception,KeyboardInterrupt) as e:
        result['fault']=str(e)
        if started_request:
            # -1 is never encoded: the native gate rejects it and freezes applied.
            pub.publish(Float64MultiArray(data=[-1.]))
            result['ramp_latch_request_sent']=True
        phase[0]='aborted_hold';until=time.monotonic()+12
        while time.monotonic()<until:rclpy.spin_once(node,timeout_sec=.02)
    finally:
        done.set();thread.join(timeout=1);log.close();checks.close()
        result.update(native_final=native,raw_can_sha256=sha(a.output_dir/'raw_can.jsonl'),manifest_sha256=sha(a.manifest))
        (a.output_dir/'execution.json').write_text(json.dumps(result,indent=2)+'\n')
        node.destroy_node();rclpy.shutdown()
        print(json.dumps(result,indent=2))
    if not result['completed']:raise SystemExit(1)


if __name__=='__main__':main()
