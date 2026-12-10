"""Receipt/scene regression only: synthetic files and ports, no robot I/O."""
import hashlib,json,sys
from pathlib import Path
from unittest.mock import Mock
import numpy as np
import pytest
from test_basic_actions import fixture,motion
from basic_actions import perform
import openarm_mcp.stage_evidence as stage


def snapshot(stamp=300):
    return {'frames':{'d415':{'source':'robot_bridge','components':{'image':{'received_unix_ns':stamp}}}}}


def record(tmp_path,*,outcome='contact_candidate',release=False,pending=False):
    directory=stage.BASE/'general_receipt';directory.mkdir(parents=True,exist_ok=True)
    result={'status':'succeeded','gripper_outcome':outcome,
            'release_pending':release,'contact_candidate_pending':pending}
    (directory/'result.json').write_text(json.dumps(result))
    marker={'status':'succeeded','bundle_id':directory.name,'driver_pid':99,
        'started_unix_ns':100,'completed_unix_ns':200,'release_pending':release,
        'gripper_outcome':outcome,'result_sha256':hashlib.sha256((directory/'result.json').read_bytes()).hexdigest()}
    stage.GENERAL.write_text(json.dumps(marker))
    return marker


def test_real_contact_receipt_cannot_be_overridden_by_empty_claim(tmp_path,monkeypatch):
    kw=fixture(tmp_path,monkeypatch);record(tmp_path)
    out=perform(motion(),snapshot=snapshot(),**kw)
    assert out['failure_type']=='carried_geometry_missing'
    assert not out['motion_attempted'];kw['port']._prepare_pose.assert_not_called()
    kw['actuators'].transport.assert_not_called();kw['mark'].assert_not_called()


def test_old_snapshot_cannot_bypass_new_contact_even_with_geometry(tmp_path,monkeypatch):
    attachment={'link_name':'openarm_right_hand_tcp','object':{'id':'held'}}
    kw=fixture(tmp_path,monkeypatch,[attachment]);record(tmp_path)
    request=motion();request['assessment']['holding_state']='candidate'
    out=perform(request,snapshot=snapshot(150),**kw)
    assert out['failure_type']=='observation_predates_physical_operation'
    kw['port']._prepare_pose.assert_not_called()


def test_receipt_supported_carry_with_geometry_and_new_frame_still_works(tmp_path,monkeypatch):
    attachment={'link_name':'openarm_right_hand_tcp','object':{'id':'held'}}
    kw=fixture(tmp_path,monkeypatch,[attachment]);record(tmp_path)
    request=motion();request['assessment']['holding_state']='candidate'
    out=perform(request,snapshot=snapshot(),**kw)
    assert out['status']=='succeeded' and out['contact_candidate_pending']
    assert not out['object_grasp_confirmed']
    assert out['attached_objects_after']==[attachment]


def test_candidate_fact_survives_non_gripper_primitive_receipt(tmp_path,monkeypatch):
    kw=fixture(tmp_path,monkeypatch);record(tmp_path,outcome=None,pending=True)
    out=perform(motion(),snapshot=snapshot(),**kw)
    assert out['failure_type']=='carried_geometry_missing'
    kw['actuators'].transport.assert_not_called()


def test_open_after_contact_does_not_turn_release_into_empty_truth(tmp_path,monkeypatch):
    kw=fixture(tmp_path,monkeypatch);record(tmp_path)
    req={'action':'gripper','gripper_command':'open','assessment':{'holding_state':'empty','reason':'incorrect empty claim'}}
    out=perform(req,snapshot=snapshot(),**kw)
    assert out['status']=='succeeded' and out['release_pending']
    assert not out['contact_candidate_pending'] # clamp opened, object state not confirmed
    assert not out['object_grasp_confirmed'] and not out['task_success']


def test_unconfirmed_empty_close_not_promoted_to_contact_candidate(tmp_path,monkeypatch):
    kw=fixture(tmp_path,monkeypatch);record(tmp_path,outcome='contact_or_empty_close_unconfirmed')
    out=perform(motion(),snapshot=snapshot(),**kw)
    assert out['status']=='succeeded' and not out['contact_candidate_pending']
    assert not out['object_grasp_confirmed']


def test_mature_closed_receipt_also_prevents_empty_plan(tmp_path,monkeypatch):
    kw=fixture(tmp_path,monkeypatch)
    monkeypatch.setattr(stage.StageEvidence,'current',lambda self,snapshot=None:{
        'phase':'closed','receipt':{'driver_pid':99,'completed_unix_ns':200}})
    out=perform(motion(),snapshot=snapshot(),**kw)
    assert out['failure_type']=='carried_geometry_missing'
    old=perform(motion(),snapshot=snapshot(150),**kw)
    assert old['failure_type']=='observation_predates_physical_operation'
    kw['actuators'].transport.assert_not_called()


def test_release_pending_survives_newer_ordinary_receipt_and_no_attachment(tmp_path,monkeypatch):
    kw=fixture(tmp_path,monkeypatch);record(tmp_path,outcome='opening_sequence_finished',release=True)
    monkeypatch.setattr(stage.StageEvidence,'current',lambda self,snapshot=None:{
        'phase':'local','receipt':{'driver_pid':99,'completed_unix_ns':250}})
    out=perform(motion(),snapshot=snapshot(),**kw)
    assert out['failure_type']=='release_scene_reconciliation_required'
    kw['port']._prepare_pose.assert_not_called()


def test_general_projection_does_not_hide_pending_release_after_new_receipt(tmp_path,monkeypatch):
    fixture(tmp_path,monkeypatch);record(tmp_path,outcome='opening_sequence_finished',release=True)
    retained=tmp_path/'retained.json';retained.write_text(json.dumps({'driver_pid':99}))
    monkeypatch.setattr(stage,'RETAINED',retained)
    stage.RECEIPT.write_text(json.dumps({'completed_unix_ns':250}))
    out=stage.StageEvidence().current()
    assert out['phase']=='unknown' and out['release_pending']
    assert out['stage_origin']=='release_scene_reconciliation_required'


def test_tampered_receipt_is_not_a_physical_fact(tmp_path,monkeypatch):
    kw=fixture(tmp_path,monkeypatch);marker=record(tmp_path)
    (stage.BASE/marker['bundle_id']/'result.json').write_text(json.dumps({'status':'succeeded','gripper_outcome':None}))
    with pytest.raises(ValueError,match='general_result_changed'):
        perform(motion(),snapshot=snapshot(),**kw)
    kw['actuators'].transport.assert_not_called()


def test_original_guarded_runner_cannot_ignore_pending_release(tmp_path,monkeypatch):
    fixture(tmp_path,monkeypatch);record(tmp_path,outcome='opening_sequence_finished',release=True)
    import runner,observation_pose,execute_moveit_then_pose6d
    directory=tmp_path/'new_plan';directory.mkdir()
    monkeypatch.setattr(runner,'load_bundle',lambda *args:(directory,{'skill':'move_to_observation_pose','driver_pid':99,'revision':'fixture'},{}))
    monkeypatch.setattr(runner,'apply_environment',lambda *args:None)
    monkeypatch.setattr(observation_pose,'validate_reference',lambda *args:None)
    monkeypatch.setattr(execute_moveit_then_pose6d,'validate_files',lambda *args:(np.eye(4),{}))
    monkeypatch.setattr(runner,'load_opening_preparation',lambda *args:None)
    command=Mock(side_effect=AssertionError('no process may execute'))
    out=runner.run('new_plan','move_to_observation_pose',execute=True,command=command)
    assert out['failure_reason']=='release_scene_reconciliation_required'
    assert not (directory/'mcp_execution_claim.json').exists();command.assert_not_called()


def test_continuation_runner_cannot_ignore_pending_release(tmp_path,monkeypatch):
    fixture(tmp_path,monkeypatch);record(tmp_path,outcome='opening_sequence_finished',release=True)
    import continuation,runner
    monkeypatch.setattr(continuation,'BASE',tmp_path/'skills')
    monkeypatch.setattr(continuation,'load',lambda *args:({'driver_pid':99,'revision':'fixture'},{}))
    monkeypatch.setattr(runner,'apply_environment',lambda *args:None)
    hardware=Mock(side_effect=AssertionError('no actuator may execute'))
    monkeypatch.setattr(continuation,'hardware',hardware)
    out=continuation.run('new_plan','lift',execute=True)
    assert out['failure_reason']=='release_scene_reconciliation_required';hardware.assert_not_called()


def test_operator_initialization_cannot_clear_pending_release(tmp_path,monkeypatch):
    fixture(tmp_path,monkeypatch);record(tmp_path,outcome='opening_sequence_finished',release=True)
    import observation_pose
    monkeypatch.setattr(observation_pose,'ROOT',tmp_path)
    port=Mock()
    directory=tmp_path/'integrations/codex_openarm_mcp/runtime/skills/new_init'
    with pytest.raises(ValueError,match='release_scene_reconciliation_required'):
        observation_pose.prepare_bundle(directory,catalog={},state={'robot':{'driver_pid':99}},port=port,initialization=True)
    port._prepare_pose.assert_not_called()
