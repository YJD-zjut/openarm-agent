#!/usr/bin/env python3
"""Design one low-to-A joint path from passive capture; no robot command I/O."""
import argparse
import hashlib
import json
from pathlib import Path
import sys
import numpy as np
import PyKDL as kdl
from analyze_whole_arm_sync import snapshots
from evaluate_mit_fixed_trial import encoding_profile
from position_code_math import intended_position_code

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from controllers.serial_chain_kinematics import SerialChainKinematics
from calibration.homing_hardware import make_gravity_chain


def time_law(u):
    return (10*u**3-15*u**4+6*u**5,
            30*u**2-60*u**3+30*u**4,
            60*u-180*u**2+120*u**3)


def design(kin, start, actual, goal, duration=56., hold=12., dt=.02):
    start,actual,goal=map(lambda q:np.asarray(q,float),(start,actual,goal))
    if any(q.shape!=(7,) or not np.isfinite(q).all() for q in (start,actual,goal)):
        raise ValueError('Require finite seven-joint vectors')
    if not (duration>0 and hold>=10 and dt>0):
        raise ValueError('Invalid timing')
    if any(abs(round(x/dt)*dt-x)>1e-8 for x in (duration,hold)):
        raise ValueError('Timing must align with the fixed sampling grid')
    for q in (start,actual,goal):
        if not kin.within_limits(q):
            raise ValueError('Hard joint limits violated')
    if not kin.within_limits(goal,.02):
        raise ValueError('Goal lacks 0.02 rad joint margin')
    t=np.arange(round(duration/dt)+1)*dt
    s,sd,sdd=time_law(t/duration)
    delta=goal-start
    q=start+s[:,None]*delta
    v=sd[:,None]*delta/duration
    a=sdd[:,None]*delta/duration**2
    # Actual-offset model is a diagnostic envelope, not predicted true tracking.
    offset=actual-start
    actual_offset=q+offset
    lower=np.minimum(np.minimum(start,actual),kin.lower_bounds+.02)
    upper=np.maximum(np.maximum(start,actual),kin.upper_bounds-.02)
    if not all(kin.within_limits(p) for p in np.vstack((q,actual_offset))):
        raise ValueError('Reference/observed-offset path crosses hard joint limit')
    if not (np.all(q>=lower-1e-12) and np.all(q<=upper+1e-12)
            and np.all(actual_offset>=lower-1e-12) and np.all(actual_offset<=upper+1e-12)):
        raise ValueError('Path reduces the available initial joint margin')
    peak_v=np.max(abs(v),axis=0); peak_a=np.max(abs(a),axis=0)
    velocity_cap=.10 if duration==24 else .05
    if np.max(peak_v)>velocity_cap or np.max(peak_a)>.02:
        raise ValueError('Exceeds proposed reference velocity or 0.02 rad/s2 acceleration cap')
    codes=np.array([[intended_position_code(float(x)) for x in row] for row in q])
    code_steps=np.max(abs(np.diff(codes,axis=0)),axis=0)
    encoded_step_velocity=code_steps*25/65535/dt
    if np.max(encoded_step_velocity)>velocity_cap:
        raise ValueError('Encoded sampled position steps exceed proposed velocity cap')
    xyz=np.array([kin.forward(p)[:3,3] for p in q])
    samples=[dict(t=float(tt),phase='reentry',q=p.tolist(),dq=vv.tolist(),ddq=aa.tolist())
             for tt,p,vv,aa in zip(t,q,v,a)]
    # Exact endpoint is already sampled. Hold covers a full further 12 seconds.
    for i in range(1,round(hold/dt)+1):
        samples.append(dict(t=round(duration+i*dt,8),phase='reentry_hold',q=goal.tolist(),dq=[0.]*7,ddq=[0.]*7))
    return dict(execution_allowed=False,offline_only=True,motion_duration_sec=duration,
                hold_duration_sec=hold,period_sec=dt,samples=samples,
                start_reference_rad=start.tolist(),start_actual_rad=actual.tolist(),
                initial_reference_error_rad=(start-actual).tolist(),target_reference_rad=goal.tolist(),
                start_codes=[intended_position_code(float(x)) for x in start],
                goal_codes=[intended_position_code(float(x)) for x in goal],
                joint_delta_deg=np.degrees(delta).tolist(),peak_velocity_rad_s=peak_v.tolist(),
                peak_acceleration_rad_s2=peak_a.tolist(),hard_limits_pass=True,
                proposed_reference_velocity_cap_rad_s=velocity_cap,
                maximum_sampled_position_code_steps=code_steps.tolist(),
                encoded_step_velocity_rad_s=encoded_step_velocity.tolist(),
                quantization_note='Finite differences of quantized position have step acceleration; smooth acceleration cap applies before encoding, not to physical motor acceleration. Runtime timing and actual velocity still require monitoring.',
                adaptive_margin_lower_rad=lower.tolist(),adaptive_margin_upper_rad=upper.tolist(),
                initial_below_0p02_margin_joints=[j+1 for j in range(7) if min(start[j],actual[j])-kin.lower_bounds[j]<.02],
                reference_model_start_xyz_m=xyz[0].tolist(),reference_model_end_xyz_m=xyz[-1].tolist(),
                reference_model_delta_mm=((xyz[-1]-xyz[0])*1000).tolist(),
                reference_model_xyz_min_m=xyz.min(axis=0).tolist(),reference_model_xyz_max_m=xyz.max(axis=0).tolist(),
                collision_scene_required=False,payload_operator_report='无负载',
                limits_note='Initial joint margin may be below 0.02 rad; hard bounds remain enforced and margin is not reduced. Actual-offset envelope is not a dynamic prediction.')


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--capture',type=Path,required=True)
    p.add_argument('--ranges',type=Path,required=True)
    p.add_argument('--trajectory-a',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True)
    p.add_argument('--reentry-duration',type=int,choices=(24,56),default=56)
    p.add_argument('--continuation',action='store_true',help='Separate reviewed continuation from retained reference; no reset')
    p.add_argument('--monitor-v2',action='store_true',help='Prepare separate operating-policy proposal; not permission to move')
    args=p.parse_args()
    raw=args.capture.read_bytes(); rows=[json.loads(l) for l in raw.splitlines() if l.strip()]
    ranges=encoding_profile(json.loads(args.ranges.read_text()))
    data,rejected=snapshots(rows,ranges,.02,.025)
    if len(data)<100 or data[-1]['t']-data[0]['t']<3:
        raise ValueError('Need at least 3 seconds of complete fresh seven-axis samples')
    if max(b['t']-a['t'] for a,b in zip(data,data[1:]))>.10:
        raise ValueError('Initial capture contains a >100 ms synchronized-data gap')
    if any(s['motor_states']!=[1]*7 for s in data):
        raise ValueError('All seven joints must remain enabled')
    actual=np.array([s['actual_rad'] for s in data]); command=np.array([s['command_rad'] for s in data])
    if np.max(np.ptp(actual,axis=0))>.003 or np.max(np.ptp(command,axis=0))>1e-8:
        raise ValueError('Reference or actual is not stationary')
    if args.continuation and args.reentry_duration!=24:
        p.error('Continuation is a separately reviewed 24-second profile')
    if args.monitor_v2 and not args.continuation:
        p.error('v2 proposal requires explicit continuation and 24-second profile')
    initial_error_gate=.02 if args.continuation else .01
    if np.max(abs(command-actual))>initial_error_gate:
        raise ValueError('Current reference error exceeds reentry preflight proposal')
    urdf=ROOT/'generated/v10_bimanual_stock_gravity.urdf'
    kin=SerialChainKinematics.from_urdf_file(urdf,'right')
    a=json.loads(args.trajectory_a.read_text())
    result=design(kin,command[-1],actual[-1],a['seed_reference_rad'],duration=args.reentry_duration)
    solver=kdl.ChainDynParam(make_gravity_chain(urdf),kdl.Vector(0,0,-9.81))
    peak=np.zeros(7); offset=actual[-1]-command[-1]
    for sample in result['samples']:
        if sample['phase']!='reentry': continue
        for q in (np.array(sample['q']),np.array(sample['q'])+offset):
            qa,tau=kdl.JntArray(7),kdl.JntArray(7)
            for j in range(7): qa[j]=float(q[j])
            if solver.JntToGravity(qa,tau)<0: raise ValueError('Gravity model failed')
            peak=np.maximum(peak,np.abs([tau[j]*.75 for j in range(7)]))
    caps=[6,6,3.5,3.5,2,1.5,1.5]
    result.update(gravity_peak_requested_sdk=peak.tolist(),gravity_caps_sdk=caps,
                  gravity_no_clipping_model=bool(np.all(peak<=caps)),
                  capture_source=str(args.capture),capture_sha256=hashlib.sha256(raw).hexdigest(),
                  rejected_snapshots=rejected,trajectory_a_source=str(args.trajectory_a),
                  trajectory_a_sha256=hashlib.sha256(args.trajectory_a.read_bytes()).hexdigest(),
                  urdf_sha256=hashlib.sha256(urdf.read_bytes()).hexdigest(),
                  historical_basis=f'logs/fixed_baseline_reentry_screen_20261102_v3.json segment 1; updated current reference start and exact frozen A endpoint; {args.reentry_duration} s motion; original historical motion was 12 s.',
                  deployment_manifest=str(ROOT/'generated/stage3_transport_repair_20261105/staging/manifest.json'))
    result['expected_kp_codes']=[round(x*4095/500) for x in data[-1]['kp']]
    result['expected_kd_codes']=[round(x*4095/5) for x in data[-1]['kd']]
    executor='scripts/run_reviewed_mit_a_reentry_24s.py' if args.reentry_duration==24 else 'scripts/run_reviewed_mit_a_reentry.py'
    if args.continuation: executor='scripts/run_reviewed_mit_a_continuation.py'
    if args.monitor_v2: executor='scripts/run_reviewed_mit_a_reentry_v2.py'
    result['continuation']=args.continuation
    result['executor_script']=executor
    result['executor_sha256']=hashlib.sha256((ROOT/executor).read_bytes()).hexdigest()
    result['execution_guardrails']=dict(initial_actual_difference_rad=.003,initial_reference_error_rad=initial_error_gate,
        reference_start_codes_exact=True,feedback_or_command_max_age_sec=.10,
        max_tracking_error_rad=.06,max_reported_velocity_rad_s=.25 if args.continuation else .15 if args.reentry_duration==24 else .10,
        max_publisher_gap_sec=.06,max_model_tcp_drop_below_start_m=.005,
        final_can_code_confirmation_sec=.3,stop_is_not_immediate=True)
    if args.continuation:
        result['execution_guardrails']['position_window_sec']=.10
        result['execution_guardrails']['max_position_window_velocity_rad_s']=.12
        result['supervision_change_note']='Proposal only: instantaneous reported-speed gate 0.15 to 0.25 rad/s, plus 100 ms position-derived 0.12 rad/s gate; initial error gate 0.01 to 0.02 rad for documented retained preload. No control parameter or gain changes.'
    if args.monitor_v2:
        from mit_operating_monitor import OperatingPolicy
        result['monitor_revision']='v2'
        result['initial_actual_model_xyz_m']=kin.forward(actual[-1])[:3,3].tolist()
        result['model_height_floor_m']=result['initial_actual_model_xyz_m'][2]-.005
        result['operating_policy']=OperatingPolicy().to_dict()
        result['execution_guardrails'].pop('max_position_window_velocity_rad_s',None)
        result['execution_guardrails']['position_window_review_rad_s']=.12
        result['execution_guardrails']['position_window_stop_upper_rad_s']=result['operating_policy']['window_stop_upper_rad_s']
        result['execution_guardrails']['model_z_floor_basis']='captured actual-joint FK, not retained-reference FK'
        result['supervision_change_note']='Position-window stop upper bound 0.20 rad/s approved by operator 2026-12-08. Per-joint receive-time monitor retains 0.12 diagnostic review and raw reported speed >0.25 stop. Original other guards remain; this plan does not itself authorize execution.'
        paths=['scripts/mit_operating_monitor.py','scripts/mit_position_window_review.py',
               'scripts/position_code_math.py','scripts/prepare_mit_a_reentry.py',
               'scripts/analyze_mit_tracking_offline.py','scripts/evaluate_mit_fixed_trial.py',
               'src/controllers/serial_chain_kinematics.py']
        result['additional_artifacts_sha256']={p:hashlib.sha256((ROOT/p).read_bytes()).hexdigest() for p in paths}
    if not result['gravity_no_clipping_model']: raise ValueError('Predicted existing gravity clipping')
    with args.output.open('x') as out: json.dump(result,out,indent=2,allow_nan=False)
    print(json.dumps({k:v for k,v in result.items() if k!='samples'},indent=2))


if __name__=='__main__': main()
