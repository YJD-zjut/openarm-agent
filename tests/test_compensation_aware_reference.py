"""Regression on this trial's recorded encoder anchor; no hardware I/O."""
import json
from pathlib import Path
import numpy as np
import pytest
from planning.compensation_aware_reference import bounded_reference
from controllers.serial_chain_kinematics import SerialChainKinematics
ROOT=Path(__file__).resolve().parents[1]
def recorded_case():
    p=ROOT/'logs/agent_oblique_pregrasp_20261130'
    rows=[json.loads(s) for s in (p/'anchor_receiver/raw_can.jsonl').read_text().splitlines()]
    q={r['joint']:r['decoded']['q'] for r in rows if r.get('kind')=='actual'}
    actual=np.array([q[j] for j in range(1,8)])
    wire=np.array(json.load(open(p/'handoff/handoff_result.json'))['retained_reference_rad'])
    goal=np.array(json.load(open(ROOT/'results/agent_restart_20261130_1796009473715929446/execution_preparation/goal.json'))['key_tcp_poses']['pregrasp'])
    model=SerialChainKinematics.from_urdf_file(ROOT/'generated/v10_bimanual_stock_gravity.urdf','right')
    return model,actual,wire,goal

def test_recorded_j6_failure_now_has_bounded_same_goal_solution():
    model,q,wire,goal=recorded_case();ref,e=bounded_reference(model,q,wire,goal)
    command=ref[:,1:]+wire-q
    np.testing.assert_allclose(command[0],wire,atol=1e-12)
    assert np.all(command>=model.lower_bounds) and np.all(command<=model.upper_bounds)
    assert np.all(ref[:,1:]>=model.lower_bounds) and np.all(ref[:,1:]<=model.upper_bounds)
    assert model.upper_bounds[5]-command[-1,5]>=np.deg2rad(2)-1e-8
    assert e['endpoint_position_residual_mm']<.1
    assert e['endpoint_orientation_residual_deg']<.1
    assert not e['execution_authorized']
    # It reaches and holds once; no automatic return or replay.
    np.testing.assert_allclose(ref[-1,1:],ref[-50,1:],atol=1e-12)

def test_out_of_range_anchor_cannot_generate_motion():
    m,q,w,g=recorded_case();w[5]=m.upper_bounds[5]+.01
    with pytest.raises(ValueError,match='anchor_outside'):bounded_reference(m,q,w,g)


def test_latest_lift_local_solver_failure_recovers_with_same_goal_and_bounds():
    p=ROOT/'integrations/codex_openarm_mcp/acceptance/lift_unreachable_diagnosis_20261203/solver_replay.json'
    data=json.loads(p.read_text());actual=np.array(data['actual_q']);wire=np.array(data['wire_q']);goal=np.array(data['goal'])
    model=SerialChainKinematics.from_urdf_file(ROOT/'generated/v10_bimanual_stock_gravity.urdf','right')
    ref,e=bounded_reference(model,actual,wire,goal,motion_seconds=24.)
    assert len(e['solver_attempts'])>1
    assert not e['solver_attempts'][0]['accepted'] and e['solver_attempts'][-1]['accepted']
    assert e['endpoint_position_residual_mm']<=.1 and e['endpoint_orientation_residual_deg']<=.1
    command=ref[:,1:]+wire-actual
    assert np.all(command>=model.lower_bounds) and np.all(command<=model.upper_bounds)
    np.testing.assert_array_equal(ref[0,1:],actual)
    np.testing.assert_allclose(command[0],wire,atol=1e-12)
    endpoint=model.forward(ref[-1,1:])
    np.testing.assert_allclose(endpoint[:3,3],goal[:3,3],atol=.0001)
    assert e['planning_reserve_deg']==pytest.approx(2.) and not e['execution_authorized']


def test_failed_multistart_is_finite_and_reports_attempts(monkeypatch):
    from types import SimpleNamespace
    import planning.compensation_aware_reference as module
    calls=[]
    def solve(error,start,**kwargs):
        calls.append((start.copy(),kwargs['bounds']));return SimpleNamespace(x=start,nfev=800)
    monkeypatch.setattr(module,'least_squares',solve)
    model=SimpleNamespace(lower_bounds=np.full(7,-2.),upper_bounds=np.full(7,2.),within_limits=lambda q:True,forward=lambda q:np.eye(4))
    goal=np.eye(4);goal[2,3]=1.
    with pytest.raises(ValueError,match='compensated_goal_not_reachable') as failure:
        bounded_reference(model,np.zeros(7),np.zeros(7),goal)
    assert len(calls)==5 and len(failure.value.solver_attempts)==5
    assert all(np.array_equal(calls[0][1][0],row[1][0]) and np.array_equal(calls[0][1][1],row[1][1]) for row in calls)
