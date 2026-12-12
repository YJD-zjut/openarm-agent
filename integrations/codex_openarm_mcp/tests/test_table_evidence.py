"""Offline signed finger/plane diagnostics, no hardware or scene writes."""
import numpy as np
import pytest
from openarm_mcp.grasp_preview import CameraCalibration
from openarm_mcp.table_evidence import TableEvidence, preview_gaps


def test_preview_distances_are_signed_and_translation_equivariant():
    g = CameraCalibration()
    table = TableEvidence(g, .044)
    a = np.eye(4)
    b = a.copy()
    b[:3,3] = .5 * table.normal
    candidates = [{'key_tcp_poses':{'grasp':t}} for t in (a,b)]
    info, gaps = preview_gaps(g, candidates)
    assert info['endpoint_only'] and not info['execution_authorized']
    for side in ('left','right'):
        assert gaps[0][side] < 0 < gaps[1][side]
        assert gaps[1][side]-gaps[0][side] == pytest.approx(500.)
    assert not preview_gaps(g,[{}])[0]['available']
    with pytest.raises(ValueError):
        table.minimum([a*np.nan])


def test_path_minimum_includes_interior_and_rejects_wrong_order():
    g = CameraCalibration()
    t = TableEvidence(g,.044)
    qs = np.zeros((3,7))
    qs[1,1] = .3
    poses = [g.model.forward(q) for q in qs]
    if t.minimum([poses[1]])['left'] > t.minimum([poses[0]])['left']:
        qs = qs[[1,0,1]]
    plan = dict(joint_names=g.model.joint_names,points=[dict(positions=q) for q in qs])
    ref = np.c_[np.arange(3),qs]
    info = t.paths(g.model,plan,ref)
    assert info['moveit_waypoints']==info['final_approach_reference']
    assert info['moveit_waypoints']['minimum_mm']['left'] < t.minimum([g.model.forward(qs[0])])['left']
    plan['joint_names'] = list(reversed(g.model.joint_names))
    with pytest.raises(ValueError,match='joint_order'):
        t.paths(g.model,plan,ref)


def test_history_is_stage_specific_and_optional(monkeypatch):
    from openarm_mcp import table_evidence as te
    monkeypatch.setattr(te,'read_json',lambda _: [
        dict(stage='alignment',max_finger_loss_mm=4),
        dict(stage='pregrasp_correction',max_finger_loss_mm=19)])
    r=te.historical_context(3)
    assert r['hypothetical_remaining_mm']==-1 and r['trials']==1
    monkeypatch.setattr(te,'read_json',lambda _: [])
    assert te.historical_context(3)=={'available':False}
