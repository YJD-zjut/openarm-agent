"""Mock orchestration only: no ROS, Bridge, CAN or physical opening."""
import hashlib
import importlib.util
import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

ROOT=Path(__file__).resolve().parents[3]
def module(name):
    path=ROOT/'integrations/codex_openarm_mcp/execution_worker'/f'{name}.py'
    spec=importlib.util.spec_from_file_location('opening_test_'+name,path)
    m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m


def fixtures():
    before={'driver_pid':12,'full_joint_state':{'position':[.012]}}
    after={'driver_pid':12,'full_joint_state':{'position':[.0438]}}
    bundle={'pregrasp':{},'requires_open':True,'open':{'target_position':.044,'duration':3.,'steps':20}}
    port=Mock()
    port.check_opening_sweep.return_value={'status':'succeeded'}
    port.motion_start_matches.return_value=True
    port.validate_grasp.return_value={'status':'succeeded'}
    port.revalidate_motion.return_value={'status':'succeeded'}
    port.refresh_motion_start.return_value={'status':'succeeded','bundle':{'plan':'fresh'}}
    backend=Mock();backend.open_prepared.return_value={'status':'succeeded'}
    reader=Mock(side_effect=[before,after])
    spec={'driver_pid':12,'revision':'r','candidate':{'key_tcp_poses':{'grasp':[]}},'candidate_index':0,'planning_settings':{'opening_target_m':.044,'opening_duration_s':3.,'opening_steps':20}}
    ctx={'admitted_pregrasp':{'plan':'admitted'},'results':[]}
    return spec,port,reader,backend,ctx


def invoke(spec,port,reader,backend,ctx):
    return module('opening_preparation').opening_stage(spec,port=port,runtime_reader=reader,backend=backend,context=ctx)


def test_actual_post_open_feedback_revalidates_the_admitted_path():
    spec,port,reader,backend,ctx=fixtures()
    result=invoke(spec,port,reader,backend,ctx)
    assert result['status']=='succeeded'
    assert not result['arm_trajectory_sent_by_opening_stage']
    assert port.revalidate_motion.call_args.args==({'plan':'admitted'},{'robot':result['robot_after']})
    port.refresh_motion_start.assert_not_called()
    port.prepare_grasp_candidate.assert_not_called()
    assert result['robot_after']['full_joint_state']['position']==[.0438]
    assert ctx['state']['artifacts']['grasp_bundle']['pregrasp']=={'plan':'admitted'}
    backend.open_prepared.assert_called_once_with(ctx)


@pytest.mark.parametrize('stage',['driver','prepare','validate','open','revalidate'])
def test_failure_never_advances_to_the_next_operation(stage):
    spec,port,reader,backend,ctx=fixtures()
    if stage=='driver':spec['driver_pid']=99
    if stage=='prepare':port.check_opening_sweep.return_value={'status':'failed','error':'opening_sweep_collision'}
    if stage=='validate':port.validate_grasp.return_value={'status':'failed'}
    if stage=='open':backend.open_prepared.return_value={'status':'unknown'}
    if stage=='revalidate':
        port.revalidate_motion.return_value={'status':'failed','error':'path_collision'}
        port.refresh_motion_start.return_value={'status':'failed'}
    result=invoke(spec,port,reader,backend,ctx)
    assert result['status']!='succeeded'
    if stage in ('driver','prepare','validate'):backend.open_prepared.assert_not_called()
    if stage!='revalidate':port.revalidate_motion.assert_not_called()


def test_old_bundle_without_opening_artifact_keeps_original_behavior(tmp_path):
    assert module('runner').load_opening_preparation(tmp_path,{}, {}) is None


def test_opening_artifact_binds_identity_hash_and_exact_pregrasp(tmp_path):
    worker=module('runner')
    goal=[[1,0],[0,1]]
    goal_path=tmp_path/'goal.json';goal_path.write_text(json.dumps({'key_tcp_poses':{'pregrasp':goal}}))
    spec={'source':'original_prepare_grasp_candidate','replay':False,'driver_pid':12,'revision':'r',
          'candidate':{'face_alignment':{'policy':'opposing_box_faces_v2'},'key_tcp_poses':{'pregrasp':goal}}}
    path=tmp_path/'opening_preparation.json';path.write_text(json.dumps(spec))
    manifest={'opening_preparation':True,'driver_pid':12,'revision':'r',
              'sha256':{'opening_preparation':hashlib.sha256(path.read_bytes()).hexdigest()}}
    assert worker.load_opening_preparation(tmp_path,manifest,{'goal':goal_path})==spec
    manifest['driver_pid']=13
    with pytest.raises(ValueError,match='identity_mismatch'):worker.load_opening_preparation(tmp_path,manifest,{'goal':goal_path})
    path.write_text('{}')
    with pytest.raises(ValueError,match='hash_mismatch'):worker.load_opening_preparation(tmp_path,manifest,{'goal':goal_path})


def test_driver_change_after_open_is_unknown_and_never_validates_motion():
    spec,port,reader,backend,ctx=fixtures()
    reader.side_effect=[{'driver_pid':12},{'driver_pid':13}]
    result=invoke(spec,port,reader,backend,ctx)
    assert result['status']=='unknown'
    backend.open_prepared.assert_called_once()
    port.revalidate_motion.assert_not_called()


def test_runner_dry_run_does_not_import_or_call_opening(tmp_path,monkeypatch):
    import sys
    worker=module('runner')
    paths={k:tmp_path/(k+'.json') for k in ('plan','goal','review')}
    manifest={'driver_pid':12,'revision':'r','goal_key':'target'}
    monkeypatch.setattr(worker,'load_bundle',lambda *args:(tmp_path,manifest,paths))
    monkeypatch.setattr(worker,'load_opening_preparation',lambda *args:{'requires_open':True})
    monkeypatch.setitem(sys.modules,'observation_pose',SimpleNamespace(require_local_preparation=lambda manifest: None))
    monkeypatch.setitem(sys.modules,'execute_moveit_then_pose6d',SimpleNamespace(validate_files=lambda args:(None,{})))
    opening=Mock();monkeypatch.setitem(sys.modules,'opening_preparation',SimpleNamespace(run=opening))
    result=worker.run('prepared','approach',execute=False)
    assert result['status']=='validated_not_executed'
    assert result['opening_preparation_present']
    opening.assert_not_called()
    assert not (tmp_path/'mcp_execution_claim.json').exists()


def test_runner_opening_failure_never_enters_controller_handoff(tmp_path,monkeypatch):
    import sys
    worker=module('runner')
    paths={k:tmp_path/(k+'.json') for k in ('plan','goal','review')}
    manifest={'driver_pid':12,'revision':'r','goal_key':'target','requires_retained_jtc_handoff':True}
    monkeypatch.setattr(worker,'load_bundle',lambda *args:(tmp_path,manifest,paths))
    monkeypatch.setattr(worker,'load_opening_preparation',lambda *args:{'requires_open':True})
    monkeypatch.setitem(sys.modules,'observation_pose',SimpleNamespace(require_local_preparation=lambda manifest: None))
    hooks=Mock();hooks.return_value.preflight.return_value={}
    monkeypatch.setitem(sys.modules,'execute_moveit_then_pose6d',SimpleNamespace(validate_files=lambda args:(None,{}),HardwareHooks=hooks))
    opening=Mock(return_value={'status':'unknown','error':'gripper_execution_unconfirmed'})
    monkeypatch.setitem(sys.modules,'opening_preparation',SimpleNamespace(run=opening))
    command=Mock()
    result=worker.run('prepared','approach',execute=True,command=command)
    assert result['status']=='unknown'
    assert result['failure_reason']=='opening_preparation_not_confirmed'
    assert not result['motion_completed']
    opening.assert_called_once();command.assert_not_called()


def test_program_binding_matches_original_artifacts_and_is_single_use(tmp_path):
    m=module('opening_preparation');worker=module('runner')
    goal=[[1,0],[0,1]]
    (tmp_path/'plan.json').write_text('{}')
    (tmp_path/'goal.json').write_text(json.dumps({'key_tcp_poses':{'target':goal}}))
    (tmp_path/'bundle.json').write_text(json.dumps({'driver_pid':12,'revision':'r','goal_key':'target','sha256':{}}))
    prepared={'requires_open':True,'source_revision':'r','candidate_id':'0',
        'pregrasp':{'plan':str(tmp_path/'plan.json'),'goal':str(tmp_path/'goal.json')},
        'open':{'target_position':.044,'duration':3.,'steps':20}}
    settings={'opening_target_m':.044,'opening_duration_s':3.,'opening_steps':20}
    candidate={'face_alignment':{'policy':'opposing_box_faces_v2'},'key_tcp_poses':{'pregrasp':goal}}
    assert m.bind(tmp_path,prepared,candidate,settings)
    manifest=json.loads((tmp_path/'bundle.json').read_text())
    spec=worker.load_opening_preparation(tmp_path,manifest,{'goal':tmp_path/'goal.json'})
    assert spec['planning_settings']==settings
    assert spec['candidate']==candidate
    (tmp_path/'mcp_execution_claim.json').write_text('{}')
    with pytest.raises(ValueError,match='already_claimed'):m.bind(tmp_path,prepared,candidate,settings)


@pytest.mark.parametrize('jtc,forward,expected',[('active','inactive',False),('inactive','active',True)])
def test_new_plan_reuses_original_active_controller_semantics(jtc,forward,expected):
    assert module('opening_preparation').retained_handoff_required({'controllers':{
        'right_joint_trajectory_controller':jtc,'right_forward_position_controller':forward}}) is expected


@pytest.mark.parametrize('controllers',[{}, {'right_joint_trajectory_controller':'active','right_forward_position_controller':'active'},
    {'right_joint_trajectory_controller':'inactive','right_forward_position_controller':'inactive'}])
def test_unsupported_controller_pair_is_not_silently_admitted(controllers):
    with pytest.raises(ValueError,match='existing_retained_handoff_startup_not_ready'):
        module('opening_preparation').retained_handoff_required({'controllers':controllers})


def test_changed_start_skips_old_path_scan_and_plans_once():
    spec,port,reader,backend,ctx=fixtures()
    port.motion_start_matches.return_value=False
    result=invoke(spec,port,reader,backend,ctx)
    assert result['status']=='succeeded'
    port.revalidate_motion.assert_not_called()
    port.prepare_grasp_candidate.assert_not_called()
    port.refresh_motion_start.assert_called_once_with({'plan':'admitted'},{'robot':result['robot_after']})
