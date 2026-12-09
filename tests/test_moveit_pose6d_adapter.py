"""File replay and stubbed CAN anchor only. No ROS node, socket or motor calls."""
import copy,importlib.util,json,sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import numpy as np
import pytest
ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('chain_adapter',ROOT/'scripts/execute_moveit_then_pose6d.py')
adapter=importlib.util.module_from_spec(spec);spec.loader.exec_module(adapter)

def arguments(tmp_path):
    return SimpleNamespace(output=tmp_path,goal_key='pregrasp',motion_seconds=8,
        config=ROOT/'logs/pose6d_full_target_20261129/bound.yaml',
        plan=tmp_path/'plan.json',goal=tmp_path/'goal.json',review=tmp_path/'review.json')

def files(tmp_path):
    a=arguments(tmp_path)
    a.plan.write_text(json.dumps({'planning_only':True,'error_code':1}))
    a.goal.write_text(json.dumps({'key_tcp_poses':{'pregrasp':np.eye(4).tolist()}}))
    review={'plan_sha256':adapter.digest(a.plan),'goal_sha256':adapter.digest(a.goal),
            'goal_key':'pregrasp','request_id':'offline','target_revision':'saved',
            'trajectory_and_correction_authorized':True,'correction_corridor_reviewed':True}
    a.review.write_text(json.dumps(review));return a,review

def test_file_only_validation(tmp_path):
    a,_=files(tmp_path);goal,r=adapter.validate_files(a);assert np.array_equal(goal,np.eye(4))

@pytest.mark.parametrize('key',['plan_sha256','goal_sha256','target_revision','correction_corridor_reviewed','trajectory_and_correction_authorized'])
def test_review_must_match_both_stages(tmp_path,key):
    a,r=files(tmp_path);r[key]=False;a.review.write_text(json.dumps(r))
    with pytest.raises(ValueError):adapter.validate_files(a)

def test_known_contact_plan_cannot_be_reused(tmp_path):
    a,_=files(tmp_path);(tmp_path/'collision_incident.json').write_text('{}')
    with pytest.raises(RuntimeError,match='collision_latched'):adapter.validate_files(a)

def test_successful_historical_seed_and_no_return(tmp_path):
    from controllers.serial_chain_kinematics import SerialChainKinematics
    a=arguments(tmp_path);h=adapter.HardwareHooks(a,np.eye(4))
    h.model=SerialChainKinematics.from_urdf_file(ROOT/'generated/v10_bimanual_stock_gravity.urdf','right')
    anchor=json.loads((ROOT/'logs/pose6d_full_target_20261129/anchor.json').read_text())
    actual=np.array(anchor['actual_rad']);wire=np.array(anchor['wire_reference_rad']);h.retained=wire.tolist()
    # Reproduce the previously executed six-dimensional endpoint, not a synthetic direction.
    goal=np.array(json.loads((ROOT/'logs/pose6d_full_target_20261129/plan_review.json').read_text())['goal_tcp_base_m'])
    # Stub the passive capture module itself: importing its ROS adapter is not
    # part of this offline test and must not require a sourced robot runtime.
    with patch.dict(sys.modules,{'run_right_pose6d_steps':SimpleNamespace(capture=lambda *args:(actual,wire))}):
        h.prepare(goal)
    rows=np.loadtxt(tmp_path/'reference.csv',delimiter=',',skiprows=1)
    assert rows[-1,0]==16 and np.allclose(rows[0,1:]+wire-actual,wire,atol=1e-12)
    endpoint=h.model.forward(rows[-1,1:])
    assert np.linalg.norm(endpoint[:3,3]-goal[:3,3])<1e-5
    assert np.allclose(endpoint[:3,:3],goal[:3,:3],atol=1e-4)
    # Last hold stays at the goal; historical out-and-back generator's return omitted.
    assert np.max(abs(rows[-1,1:]-rows[-100,1:]))<1e-8
    assert json.loads((tmp_path/'correction_binding.json').read_text())['first_command_continuity_rad']<1e-12
