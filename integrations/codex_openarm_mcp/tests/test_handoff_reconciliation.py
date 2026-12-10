"""Narrow pre-trajectory artifact reconciliation, no hardware."""
import importlib.util,json,hashlib
from pathlib import Path
import pytest


def loader():
    root=Path(__file__).resolve().parents[3]
    spec=importlib.util.spec_from_file_location('handoff_reconcile',root/'scripts/reconcile_basic_handoff_failure.py')
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module);return module


def fixture(tmp_path):
    directory=tmp_path/'general_fixture';directory.mkdir()
    execution=directory/'execution';execution.mkdir()
    h=execution/'general_fixture-handoff-0/result.json';h.parent.mkdir()
    h.write_text(json.dumps({'success':True,'trajectory_started':False,'gripper_commands':0}))
    result={'status':'unknown','motion_attempted':True,'failure_type':f"[Errno 17] File exists: '{execution}/general_fixture-0.log'"}
    return directory,result,h


def test_only_confirmed_handoff_without_pose_artifacts_is_eligible(tmp_path):
    directory,result,h=fixture(tmp_path)
    assert loader().inspect_failure(directory,result)[0]==h
    (directory/'execution/general_fixture-pose-0').mkdir()
    with pytest.raises(ValueError,match='pose_execution'):loader().inspect_failure(directory,result)


@pytest.mark.parametrize('changed',[{'success':False},{'trajectory_started':True},{'gripper_commands':1}])
def test_incomplete_or_motionful_handoff_is_not_reconciled(tmp_path,changed):
    directory,result,h=fixture(tmp_path);data=json.loads(h.read_text());data.update(changed);h.write_text(json.dumps(data))
    with pytest.raises(ValueError):loader().inspect_failure(directory,result)


def test_reconciled_reference_is_not_action_success_and_hash_is_required(tmp_path,monkeypatch):
    import openarm_mcp.stage_evidence as stage
    base=tmp_path/'skills';directory=base/'general_fixture';directory.mkdir(parents=True)
    result=directory/'result.json';result.write_text('{"status":"unknown","motion_attempted":true}')
    sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
    a=directory/'handoff_reconciliation/assessment.json';a.parent.mkdir();a.write_text(json.dumps({
        'source':'operator_authorized_verified_pretrajectory_handoff_reconciliation',
        'original_result_sha256':sha(result),'retained_sha256':'retained','driver_pid':99,
        'target_trajectory_started':False,'state_reconciled':True}))
    marker=tmp_path/'general.json';marker.write_text(json.dumps({'status':'reconciled_no_target_motion',
        'bundle_id':'general_fixture','driver_pid':99,'result_sha256':sha(result),'retained_sha256':'retained','reconciliation_sha256':sha(a)}))
    monkeypatch.setattr(stage,'GENERAL',marker);monkeypatch.setattr(stage,'BASE',base)
    m,r=stage.StageEvidence().general_record(99)
    assert m['status']=='reconciled_no_target_motion' and r['status']=='unknown'
    a.write_text('{}')
    with pytest.raises(ValueError):stage.StageEvidence().general_record(99)


def test_partial_moveit_uses_different_evidence_not_no_motion_recovery(tmp_path):
    directory,result,h=fixture(tmp_path)
    p=directory/'execution/general_fixture-pose-0/result.json';p.parent.mkdir()
    data={'error':'correction_collision_check_timeout','active_stage':'prepare_pose6d',
          'moveit_execution':{'success':True,'arm_goal_submitted':True},
          'post_moveit_feedback':{'joint_state':{'position':[0.]*7}},'gripper_commands':0,
          'retained_reference_handoff':{'switch_ok':True,'published_target_constant':True,
              'cartesian_correction_started':False,'retained_reference_rad':[0.]*7}}
    p.write_text(json.dumps(data))
    with pytest.raises(ValueError):loader().inspect_failure(directory,result)
    assert loader().inspect_post_moveit_failure(directory,result)[0]==p
    data['retained_reference_handoff']['cartesian_correction_started']=True
    p.write_text(json.dumps(data))
    with pytest.raises(ValueError):loader().inspect_post_moveit_failure(directory,result)


def test_partial_reconciliation_cannot_claim_no_target_motion(tmp_path,monkeypatch):
    import openarm_mcp.stage_evidence as stage
    base=tmp_path/'skills';directory=base/'general_fixture';directory.mkdir(parents=True)
    result=directory/'result.json';result.write_text('{"status":"unknown","motion_attempted":true}')
    sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
    a=directory/'handoff_reconciliation/assessment.json';a.parent.mkdir()
    assessment={'source':'operator_authorized_verified_post_moveit_reference_reconciliation',
        'original_result_sha256':sha(result),'retained_sha256':'retained','driver_pid':99,
        'target_trajectory_started':True,'state_reconciled':True}
    a.write_text(json.dumps(assessment))
    marker=tmp_path/'general.json'
    data={'status':'reconciled_partial_motion','bundle_id':'general_fixture','driver_pid':99,
          'result_sha256':sha(result),'retained_sha256':'retained','reconciliation_sha256':sha(a)}
    marker.write_text(json.dumps(data));monkeypatch.setattr(stage,'GENERAL',marker);monkeypatch.setattr(stage,'BASE',base)
    m,r=stage.StageEvidence().general_record(99)
    assert m['status']=='reconciled_partial_motion' and r['status']=='unknown'
    assessment['target_trajectory_started']=False;a.write_text(json.dumps(assessment))
    data['reconciliation_sha256']=sha(a);marker.write_text(json.dumps(data))
    with pytest.raises(ValueError):stage.StageEvidence().general_record(99)
