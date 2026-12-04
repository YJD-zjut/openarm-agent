#!/usr/bin/env python3
"""Freeze one original-gain A trial from the completed reentry holding state."""
import argparse
import hashlib
import json
from pathlib import Path
import sys
import numpy as np
import PyKDL as kdl
from mit_operating_monitor import OperatingPolicy
from position_code_math import intended_position_code

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from controllers.serial_chain_kinematics import SerialChainKinematics
from calibration.homing_hardware import make_gravity_chain


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--start-state',type=Path,default=ROOT/'results/mit_round1_20261105/current_A_start_state.json')
    parser.add_argument('--trial-id',default='A_original_01')
    parser.add_argument('--role',choices=['baseline','precondition','candidate'],default='baseline')
    parser.add_argument('--record-start-differences',action='store_true')
    parser.add_argument('--j2-kp',type=int,choices=[66],default=66)
    parser.add_argument('--j3-kp',type=float,choices=[60.5,80.],default=60.5)
    parser.add_argument('--deployment-manifest',type=Path,default=ROOT/'generated/stage3_j2_j3_gain_interface_20261106/staging/manifest.json')
    args=parser.parse_args()
    path=ROOT/'results/mit_round1_20261105/paths_review/A.json';raw=path.read_bytes();a=json.loads(raw)
    assert hashlib.sha256(raw).hexdigest()=='4b7fd169b2624110b2ad3cc1cf3f8320ac37acc0ac62659f2be1900bba94c1b7'
    start=json.loads(args.start_state.read_text())
    manifest_path=args.deployment_manifest
    manifest=json.loads(manifest_path.read_text());q=np.array([r['q'] for r in a['samples']])
    actual=np.array(start['actual_rad']);reference=np.array(start['reference_rad']);offset=actual-reference
    assert [intended_position_code(float(x)) for x in q[0]]==[intended_position_code(float(x)) for x in reference]
    assert np.allclose(q[0],q[-1],atol=1e-12)
    assert a['proposed_dynamic_caps_pass'] and a['urdf_velocity_pass']
    kin=SerialChainKinematics.from_urdf_file(ROOT/'generated/v10_bimanual_stock_gravity.urdf','right')
    assert all(kin.within_limits(row,.02) and kin.within_limits(row+offset,.02) for row in q)
    gravity_chain=make_gravity_chain(ROOT/'generated/v10_bimanual_stock_gravity.urdf')
    solver=kdl.ChainDynParam(gravity_chain,kdl.Vector(0,0,-9.81))
    peak=np.zeros(7)
    for row in q[::5]:
        for pose in (row,row+offset):
            qa,tau=kdl.JntArray(7),kdl.JntArray(7)
            for j in range(7):qa[j]=float(pose[j])
            assert solver.JntToGravity(qa,tau)>=0
            peak=np.maximum(peak,np.abs([tau[j]*.75 for j in range(7)]))
    assert np.all(peak<=[6,6,3.5,3.5,2,1.5,1.5])
    codes=[intended_position_code(float(x)) for x in reference]
    old=json.loads((ROOT/'results/mit_round1_20261105/reentry_v2_reviewed_plan.json').read_text())
    executor='scripts/run_fixed_mit_A_task_metrics.py'
    if args.record_start_differences:executor='scripts/run_fixed_mit_A_task_metrics.py'
    helpers=['scripts/mit_reviewed_speed_policy.py','scripts/fixed_mit_trial.py','scripts/mit_operating_monitor.py','scripts/mit_position_window_review.py',
             'scripts/position_code_math.py','scripts/prepare_mit_a_reentry.py','scripts/analyze_mit_tracking_offline.py',
             'scripts/evaluate_mit_fixed_trial.py','src/controllers/serial_chain_kinematics.py']
    conditions=dict(trajectory_sha256=hashlib.sha256(raw).hexdigest(),library_sha256=manifest['library_sha256'],
        controller_config_sha256=manifest['config_sha256'],urdf_sha256=a['urdf_sha256'],tool_frame=a['tool'],
        payload='用户确认无负载',gravity_config={'enabled':True,'scale':.75,'model_sha256':a['urdf_sha256']},
        control_interface='right_forward_position_controller/position',duration_sec=92.,
        phase_schema=list(dict.fromkeys(r['phase'] for r in a['samples'])),operating_policy=OperatingPolicy(reported_speed_stop_rad_s=.35).to_dict())
    plan=dict(offline_only=True,execution_allowed=False,single_trial_only=True,trial_id=args.trial_id,trial_role=args.role,
        trajectory_name='A',trajectory_a_source=str(path.relative_to(ROOT)),trajectory_a_sha256=hashlib.sha256(raw).hexdigest(),
        deployment_manifest=str(manifest_path),monitor_revision='v2',operating_policy=OperatingPolicy(reported_speed_stop_rad_s=.35).to_dict(),
        gravity_no_clipping_model=True,gravity_peak_requested_sdk=peak.tolist(),duration_sec=92.,
        start_reference_rad=reference.tolist(),target_reference_rad=reference.tolist(),start_actual_rad=actual.tolist(),
        initial_reference_error_rad=(reference-actual).tolist(),start_codes=codes,goal_codes=codes,
        reference_lower_rad=q.min(axis=0).tolist(),reference_upper_rad=q.max(axis=0).tolist(),
        model_height_floor_m=float(kin.forward(actual)[2,3]-.005),expected_kp_codes=old['expected_kp_codes'],
        expected_kd_codes=old['expected_kd_codes'],urdf_sha256=a['urdf_sha256'],conditions=conditions,
        executor_script=executor,executor_sha256=hashlib.sha256((ROOT/executor).read_bytes()).hexdigest(),
        additional_artifacts_sha256={h:hashlib.sha256((ROOT/h).read_bytes()).hexdigest() for h in helpers},
        initial_condition_rule='Reference codes exact; actual and initial error within 0.003 rad of captured stable A start; preserve static error; global 0.06 rad tracking gate unchanged.',
        no_gain_change=True,no_reference_reset=True,no_automatic_repeat=True)
    plan['start_state_source']=str(args.start_state)
    plan['start_state_sha256']=hashlib.sha256(args.start_state.read_bytes()).hexdigest()
    if args.record_start_differences:
        plan['initial_condition_rule']='Reference codes exact; actual/initial-error differences over 0.003 rad recorded for comparability; 0.003 rad within-initial-hold stationarity and global operating guards remain; no reference reset.'
    plan['expected_kp_codes']=[540,540,495 if args.j3_kp==60.5 else 655,475,108,163,108]
    plan['conditions']['mit_gain_codes']={'kp':plan['expected_kp_codes'],'kd':plan['expected_kd_codes']}
    plan['conditions']['right_J2_Kp_nominal']=args.j2_kp
    plan['same_pose_live_gain_protocol']=True
    plan['conditions']['right_J3_Kp_nominal']=args.j3_kp
    plan['z_metric_policy']={'five_mm_is_task_review_only':True,'scope':'fixed_A_obstacle_free_air_only'}
    plan['conditions']['z_metric_policy']=plan['z_metric_policy']
    plan['sustained_speed_policy']={'limit_rad_s':.25,'duration_sec':.03}
    plan['conditions']['sustained_speed_policy']=plan['sustained_speed_policy']
    with args.output.open('x') as f:json.dump(plan,f,indent=2)
    print(json.dumps(dict(output=str(args.output),sha256=hashlib.sha256(args.output.read_bytes()).hexdigest(),duration=92.,gravity_peak=peak.tolist()),indent=2))


if __name__=='__main__':main()
