"""Explicit return admission; no ROS, CAN or hardware."""
import sys
from pathlib import Path
import pytest
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'integrations/codex_openarm_mcp/execution_worker'))
from observation_pose import require_operator_return_stage

@pytest.mark.parametrize('phase',['global','local','approached','aligned'])
def test_explicit_return_accepts_known_preclosure_stage(phase):
    stage={'phase':phase,'stage_token':'current'}
    assert require_operator_return_stage(stage,'current') is stage

@pytest.mark.parametrize('phase',['closed','lifted','unknown','interrupted'])
def test_no_unmodeled_carry_or_unknown_return(phase):
    with pytest.raises(ValueError):require_operator_return_stage({'phase':phase})

def test_return_cannot_reuse_bundle_after_stage_change():
    with pytest.raises(ValueError,match='stage_changed'):
        require_operator_return_stage({'phase':'local','stage_token':'new'},'old')

def test_incompatible_snapshot_is_not_return_admission():
    with pytest.raises(ValueError):require_operator_return_stage({'phase':'local','snapshot_incompatible':True})


def test_real_prepare_and_worker_loader_preserve_return_stage(tmp_path,monkeypatch):
    import json
    from types import SimpleNamespace
    import observation_pose as op
    import runner
    from openarm_mcp.stage_evidence import StageEvidence
    stage={'phase':'local','stage_token':'actual-stage'}
    monkeypatch.setattr(StageEvidence,'current',lambda self:stage)
    monkeypatch.setattr(op,'ROOT',tmp_path)
    monkeypatch.setattr(op,'reference_goal',lambda:([[1,0,0,0],[0,1,0,0],[0,0,1,0],[0,0,0,1]],{}))
    base=tmp_path/'integrations/codex_openarm_mcp/runtime/skills'
    monkeypatch.setattr(runner,'BASE',base)
    source=tmp_path/'source';source.mkdir()
    for key in ('plan','goal','review'):(source/(key+'.json')).write_text(json.dumps({'target_revision':'fresh'}))
    planned={'status':'succeeded','bundle':{k:str(source/(k+'.json')) for k in ('plan','goal','review')}}
    calls=[]
    port=SimpleNamespace(_prepare_pose=lambda state,goal,revision:(calls.append((state,revision)) or planned))
    robot={'driver_pid':123,'controllers':{'right_joint_trajectory_controller':'inactive','right_forward_position_controller':'active'}}
    result=op.prepare_bundle(base/'return1',catalog={'revisions':{'d415':'fresh'}},
        state={'robot':robot},port=port,operator_return=True)
    assert result['status']=='succeeded' and len(calls)==1
    _,manifest,_=runner.load_bundle('return1','move_to_observation_pose')
    assert manifest['phase']=='local' and manifest['return_stage_token']=='actual-stage'
    assert not manifest.get('opening_preparation')
    stage['stage_token']='changed'
    with pytest.raises(ValueError,match='stage_changed'):runner.load_bundle('return1','move_to_observation_pose')
