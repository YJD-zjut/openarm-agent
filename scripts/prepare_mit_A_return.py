#!/usr/bin/env python3
"""Prepare one recovery return from retained partial-X reference; no hardware I/O."""
import hashlib
import json
from pathlib import Path
import sys
import numpy as np
import PyKDL as kdl
from prepare_mit_a_reentry import design
from mit_operating_monitor import OperatingPolicy

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from controllers.serial_chain_kinematics import SerialChainKinematics
from calibration.homing_hardware import make_gravity_chain


def main():
    out=ROOT/'results/mit_round1_20261105/A_return_once_plan.json'
    current_path=ROOT/'results/mit_round1_20261105/A_abort_current_hold_verified.json'
    current=json.loads(current_path.read_text())
    assert current['current_verified_states']==[1]*7
    assert max(current['actual_span_rad'])<.003 and max(current['reference_span_rad'])<1e-8
    a_path=ROOT/'results/mit_round1_20261105/paths_review/A.json';a=json.loads(a_path.read_text())
    canonical=json.loads((ROOT/'results/mit_round1_20261105/current_A_start_state.json').read_text())
    old=json.loads((ROOT/'results/mit_round1_20261105/reentry_v2_reviewed_plan.json').read_text())
    urdf=ROOT/'generated/v10_bimanual_stock_gravity.urdf'
    kin=SerialChainKinematics.from_urdf_file(urdf,'right')
    plan=design(kin,current['reference_rad'],current['actual_rad'],a['seed_reference_rad'],duration=8,hold=12)
    solver=kdl.ChainDynParam(make_gravity_chain(urdf),kdl.Vector(0,0,-9.81));peak=np.zeros(7)
    offset=np.array(current['actual_rad'])-current['reference_rad']
    for row in plan['samples']:
        if row['phase']!='reentry':continue
        for q in (np.array(row['q']),np.array(row['q'])+offset):
            qa,tau=kdl.JntArray(7),kdl.JntArray(7)
            for j in range(7):qa[j]=float(q[j])
            assert solver.JntToGravity(qa,tau)>=0
            peak=np.maximum(peak,np.abs([tau[j]*.75 for j in range(7)]))
    assert np.all(peak<=[6,6,3.5,3.5,2,1.5,1.5])
    # Recovery may descend toward the previous observed A posture. Do not
    # confuse that explicit recovery envelope with A's horizontal task limit.
    actual_start=kin.forward(current['actual_rad'])[:3,3]
    old_actual_start=kin.forward(canonical['actual_rad'])[:3,3]
    floor=float(min(actual_start[2],old_actual_start[2])-.005)
    executor='scripts/run_reviewed_mit_A_return_once.py'
    helpers=list(old['additional_artifacts_sha256'])
    plan.update(trajectory_purpose='return_A_reference_after_A01_abort',monitor_revision='v2',
        operating_policy=OperatingPolicy().to_dict(),deployment_manifest=old['deployment_manifest'],
        trajectory_a_source=str(a_path.relative_to(ROOT)),trajectory_a_sha256=hashlib.sha256(a_path.read_bytes()).hexdigest(),
        urdf_sha256=hashlib.sha256(urdf.read_bytes()).hexdigest(),gravity_no_clipping_model=True,
        gravity_peak_requested_sdk=peak.tolist(),expected_kp_codes=old['expected_kp_codes'],expected_kd_codes=old['expected_kd_codes'],
        model_height_floor_m=floor,initial_actual_model_xyz_m=actual_start.tolist(),previous_A_actual_model_xyz_m=old_actual_start.tolist(),
        model_height_floor_basis='Lower of current and previously observed A actual-joint FK height minus 5 mm; recovery envelope only',
        captured_state_source=str(current_path.relative_to(ROOT)),captured_state_sha256=hashlib.sha256(current_path.read_bytes()).hexdigest(),
        executor_script=executor,executor_sha256=hashlib.sha256((ROOT/executor).read_bytes()).hexdigest(),
        additional_artifacts_sha256={p:hashlib.sha256((ROOT/p).read_bytes()).hexdigest() for p in helpers},
        initial_condition_rule='Exact retained reference codes; actual and existing error within 0.003 rad of capture; unchanged global 0.06 rad gate',
        no_automatic_A_trial=True,no_automatic_retry=True,
        note='Recovery uses a smooth straight joint-space segment inside the existing tested joint corridor, not an exact reverse replay of the cubic Cartesian A path. All model FK and limits are explicit.')
    with out.open('x') as f:json.dump(plan,f,indent=2)
    print(json.dumps({k:v for k,v in plan.items() if k!='samples'},indent=2))
    print('PLAN_SHA256',hashlib.sha256(out.read_bytes()).hexdigest())


if __name__=='__main__':main()
