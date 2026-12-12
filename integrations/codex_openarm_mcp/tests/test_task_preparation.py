"""Mock/file acceptance only; these tests do not connect ROS or move hardware."""
import hashlib,json
from types import SimpleNamespace
from unittest.mock import Mock,patch
import pytest
from openarm_mcp.skill_preparation import SkillPreparation,schema
from openarm_mcp.errors import AdapterError


@pytest.fixture(autouse=True)
def isolated_evidence_directory(tmp_path,monkeypatch):
    from openarm_mcp import task_evidence
    monkeypatch.setattr(task_evidence,'BASE',tmp_path/'evidence')


def snapshot():
    return {'snapshot_id':'a'*32,'frames':{'d415':{'source':'robot_bridge','revision':'g1','image_bytes':b'jpeg'},
        'd435':{'source':'robot_bridge','revision':'l1','depth_bytes':b'depth'}},'decision_evidence':{'reference':{'applicability':'unknown'}}}


def request(**extra):
    return {'skill':'visual_align','snapshot_id':'a'*32,
        'assessment':{'revisions':{'d415':'g1','d435':'l1'},'target_still_applicable':True,'reason':'Mock evidence'},**extra}


def test_parent_resolved_from_actual_receipt_and_binary_never_sent():
    store=Mock();store.get.return_value=snapshot();reader=Mock();reader.prepared_contexts={}
    reader.stage_evidence.current.return_value={'receipt':{'bundle_id':'actual_parent'}}
    with patch('openarm_mcp.skill_preparation.subprocess.run',return_value=SimpleNamespace(returncode=0,stdout='{"status":"rejected"}')) as run:
        SkillPreparation(store,reader).call(request())
    argv=run.call_args.args[0];payload=json.loads(run.call_args.kwargs['input'])
    assert argv[-2:] == ['actual_parent','--prepare']
    assert payload['parent_bundle_id']=='actual_parent'
    assert 'image_bytes' not in payload['snapshot']['frames']['d415']
    assert '--execute' not in argv


@pytest.mark.parametrize('applicability',[None,False])
def test_unknown_or_contradicted_reviews_without_subprocess_or_fake_success(applicability):
    store=Mock();store.get.return_value=snapshot();args=request();args['assessment']['target_still_applicable']=applicability
    with patch('openarm_mcp.skill_preparation.subprocess.run') as run:
        body=SkillPreparation(store).call(args)
    run.assert_not_called()
    assert body['status']=='target_review' and body['hardware_commands']==0
    assert not body['execution_prepared'] and not body['task_terminal']
    assert body['target_applicability']==('unknown' if applicability is None else 'contradicted')


def test_mismatched_observation_rejected_before_review():
    store=Mock();store.get.return_value=snapshot();args=request();args['assessment']['revisions']['d415']='old'
    with patch('openarm_mcp.skill_preparation.subprocess.run') as run:
        with pytest.raises(AdapterError):SkillPreparation(store).call(args)
    run.assert_not_called()


def test_disarmed_task_preparation_never_writes_scene():
    store=Mock();store.get.return_value=snapshot()
    with patch('openarm_mcp.skill_preparation.subprocess.run') as run:
        with pytest.raises(AdapterError):SkillPreparation(store).call(request(skill='approach',parent_bundle_id='parent'))
    run.assert_not_called()


def test_cross_snapshot_candidate_rejected_before_worker():
    store=Mock();store.get.return_value=snapshot();reader=Mock();reader.stage_evidence.current.return_value={'phase':'local','stage_token':'t'}
    reader.call.return_value={'phase':'local','physical_phase':'local','task_context':{'phase':'local','stage_token':'t','visual_assessment':{'camera_name':'d435','target_visible':True},'evidence':{'local_target_visible':True}}}
    preview=SimpleNamespace(previews={'p':({'snapshot_id':'b'*32},[])})
    with patch('openarm_mcp.skill_preparation.subprocess.run') as run:
        with pytest.raises(AdapterError):SkillPreparation(store,reader,armed=True,grasp_preview=preview).call(
            request(skill='approach',parent_bundle_id='parent',preview_id='p',candidate_id='c'))
    run.assert_not_called()


def test_selected_snapshot_artifacts_are_immutable_and_tamper_detected(tmp_path,monkeypatch):
    from openarm_mcp import task_evidence as e
    monkeypatch.setattr(e,'BASE',tmp_path)
    snap=snapshot();ref=e.persist(snap);again=e.persist({**snap,'later_advisory_age':50})
    assert ref==again
    restored,folder=e.load(ref)
    assert restored['snapshot_id']==snap['snapshot_id']
    assert 'image_bytes' not in restored['frames']['d415']
    (folder/'d415.rgb.jpg').write_bytes(b'changed')
    with pytest.raises(ValueError):e.load(ref)


def test_claimed_bundle_cannot_be_rebound(tmp_path):
    from openarm_mcp.task_evidence import bind
    (tmp_path/'mcp_execution_claim.json').write_text('{}')
    with pytest.raises(ValueError,match='claimed_bundle'):bind(tmp_path,{})


def test_no_model_coordinate_or_script_parameters():
    props=schema()['properties']
    assert not set(props)&{'goal','tcp','path','command','shell','python'}


def test_compact_snapshot_preserves_evidence_and_does_not_refetch():
    from test_observation_tools import MockReader
    from openarm_mcp.observation_tools import ObservationTools
    reader=MockReader();service=ObservationTools(reader=reader)
    full,_=service.call('get_robot_snapshot',{})
    compact,images=service.call('get_robot_snapshot',{'snapshot_id':full['snapshot_id'],'detail':'decision'})
    assert len(reader.calls)==2
    assert compact['frames']==full['frames'] and compact['snapshot_id']==full['snapshot_id']
    assert len([x for x in images if x.type=='image'])==2
    assert not compact['cross_camera_synchronized']


def test_program_prepared_phase_is_distinct_from_physical_stage():
    from test_skill_reader import fixture
    reader,args,_=fixture()
    reader.stage_evidence=SimpleNamespace(current=lambda *a:{'phase':'local','evidence':{},'stage_token':'actual','stage_origin':'Mock actual receipt'})
    reader.prepared_contexts[args['snapshot_id']]={'phase':'prepared','source_phase':'local','stage_token':'actual',
        'skill':'approach','bundle_id':'new','evidence':{'current_geometry_ready':True,'path_reviewed':True}}
    body=reader.call('get_available_skills',{'snapshot_id':args['snapshot_id']})
    assert body['phase']=='prepared' and body['physical_phase']=='local'
    assert next(s for s in body['skills'] if s['name']=='approach')['evidence_supported']
    assert reader.stage_evidence.current()['phase']=='local'


def test_execution_returns_post_motion_snapshot_without_extra_agent_roundtrip():
    import asyncio
    from mcp import types
    from openarm_mcp.server import create_server
    from openarm_mcp.observation_tools import ObservationTools
    from test_observation_tools import MockReader
    observations=ObservationTools(reader=MockReader())
    execution=SimpleNamespace(armed=True,call=Mock(return_value={'status':'succeeded','task_success':False}))
    server=create_server(observations,skill_execution=execution)
    async def check():
        handler=server.get_request_handler('tools/call').handler
        result=await handler(None,types.CallToolRequestParams(name='execute_skill',arguments={'skill':'approach','bundle_id':'mock'}))
        assert not result.is_error
        assert result.structured_content['post_motion_observation']['snapshot_id']
        assert not result.structured_content['task_success']
        assert execution.call.call_count==1
    asyncio.run(check())


def test_fixed_ros_bootstrap_preserves_arguments_and_never_reads_input(monkeypatch):
    import importlib.util
    from pathlib import Path
    from openarm_mcp.skill_execution import ROOT
    spec=importlib.util.spec_from_file_location('fixed_task_runner',ROOT/'integrations/codex_openarm_mcp/execution_worker/runner.py')
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    monkeypatch.delenv('OPENARM_PREPARATION_ROS_READY',raising=False)
    with patch.object(module.os,'execv') as execute:
        module.preparation_environment()
    program,args=execute.call_args.args
    assert program=='/bin/bash' and '"$@"' in args[2]
    assert 'source /opt/ros/humble/setup.bash' in args[2]
    assert 'ros2 launch' not in args[2] and 'systemctl' not in args[2]


def test_approached_recovery_rejects_missing_current_visual_context():
    store=Mock();store.get.return_value=snapshot();reader=Mock()
    reader.call.return_value={'phase':'approached','physical_phase':'approached'}
    with patch('openarm_mcp.skill_preparation.subprocess.run') as worker:
        with pytest.raises(AdapterError):
            SkillPreparation(store,reader,armed=True).call(request(skill='approach',parent_bundle_id='parent'))
    worker.assert_not_called()


def test_bound_depth_availability_reports_missing_camera_and_distinct_geometry(tmp_path,monkeypatch):
    from openarm_mcp import task_evidence as e
    monkeypatch.setattr(e,'BASE',tmp_path/'evidence')
    snap=snapshot();ref=e.persist(snap);bundle=tmp_path/'bundle';bundle.mkdir()
    (bundle/'bundle.json').write_text(json.dumps({'driver_pid':5,'revision':'g1','sha256':{}}))
    e.bind(bundle,ref,{'snapshot_id':'old','revision':'old:g','geometry_evidence':{}})
    bound=json.loads((bundle/'decision_evidence_reference.json').read_text())
    assert bound['raw_depth_available_by_camera']=={'d415':False,'d435':True}
    assert bound['capture_received_unix_ns'] is None
    assert bound['geometry_snapshot_id']=='old' and not bound['geometry_is_same_snapshot']


def test_approved_recovery_preserves_real_phase_and_binds_current_receipt():
    from copy import deepcopy
    from openarm_mcp.recovery import preparation_context,require_current_recovery
    stage={'phase':'approached','stage_token':'t','receipt':{'skill':'approach','bundle_id':'old'}}
    context={'phase':'approached','stage_token':'t','visual_assessment':{'camera_name':'d435','target_visible':True,'revision':'w1'},'evidence':{'local_target_visible':True}}
    before=deepcopy(stage);recovery=preparation_context(stage,context,'snapshot')
    assert stage==before and recovery['physical_stage_reset'] is False
    require_current_recovery(recovery,stage)
    with pytest.raises(ValueError):require_current_recovery(recovery,{**stage,'stage_token':'changed'})
    with pytest.raises(ValueError):require_current_recovery(recovery,{**stage,'receipt':{'bundle_id':'other'}})


@pytest.mark.parametrize('phase',['aligned','closed','lifted','unknown'])
def test_recovery_does_not_reopen_or_replan_from_other_physical_stages(phase):
    from openarm_mcp.recovery import preparation_context
    with pytest.raises(AdapterError):preparation_context({'phase':phase},{},'snapshot')


def test_replacement_execution_admission_checks_receipt_again(monkeypatch):
    import sys
    from pathlib import Path
    from openarm_mcp.skill_execution import ROOT
    sys.path.insert(0,str(ROOT/'integrations/codex_openarm_mcp/execution_worker'))
    from observation_pose import require_local_preparation
    stage={'phase':'approached','stage_token':'t','receipt':{'skill':'approach','bundle_id':'parent'}}
    recovery={'kind':'reprepare_after_approach_v1','source_phase':'approached','stage_token':'t',
        'parent_bundle_id':'parent','snapshot_id':'s','local_revision':'w1','physical_stage_reset':False}
    manifest={'preparation_context':{'observation_stage_token':'t','camera_name':'d435','revision':'w1',
        'evidence':{'local_target_visible':True},'recovery':recovery}}
    monkeypatch.setattr('openarm_mcp.stage_evidence.StageEvidence.current',lambda self:stage)
    require_local_preparation(manifest)
    stage['stage_token']='new'
    with pytest.raises(ValueError):require_local_preparation(manifest)


def test_same_snapshot_dual_visual_assessments_merge_without_fake_stage():
    from openarm_mcp.skill_reader import SkillReader
    from openarm_mcp.snapshot_store import SnapshotStore
    frame={'source':'robot_bridge','valid':True,'revision':'r','components':{'joint_state':{},'intrinsics':{}}}
    store=SnapshotStore();sid=store.put({'d415':frame,'d435':frame})
    stage=SimpleNamespace(current=lambda *a:{'phase':'local','stage_token':'t','stage_origin':'Mock','evidence':{}})
    reader=SkillReader(store,stage_evidence=stage)
    def assess(camera,visible=True,reason='visible'):
        return reader.call('get_available_skills',{'snapshot_id':sid,'task_goal':'pick',
            'target_assessment':{'camera_name':camera,'revision':'r','target_visible':visible,'reason':reason}})
    first=assess('d415');assert not first['task_context']['evidence'].get('local_target_visible')
    second=assess('d435');assert second['task_context']['evidence']['local_target_visible']
    assert set(second['task_context']['visual_assessments'])=={'d415','d435'}
    assert second['task_context']['visual_assessment']['camera_name']=='d435'
    assert assess('d415',reason='additional description')['phase']=='local'
    with pytest.raises(AdapterError):assess('d435',visible=False)


def test_batch_preparation_uses_only_requested_same_preview_ids_in_order():
    store=Mock();store.get.return_value=snapshot();reader=Mock();reader.prepared_contexts={}
    reader.stage_evidence.current.return_value={'phase':'local','stage_token':'t'}
    reader.call.return_value={'phase':'local','physical_phase':'local','task_context':{'phase':'local','stage_token':'t','visual_assessment':{'camera_name':'d435','target_visible':True},'evidence':{'local_target_visible':True}}}
    preview=SimpleNamespace(previews={'p':({'snapshot_id':'a'*32,'candidates':[{'candidate_id':'p:0'},{'candidate_id':'p:1'}]},[])})
    args=request(skill='approach',parent_bundle_id='parent',preview_id='p',candidate_ids=['p:1','p:0'])
    with patch('openarm_mcp.skill_preparation.subprocess.run',return_value=SimpleNamespace(returncode=0,stdout='{"status":"rejected"}')) as worker:
        SkillPreparation(store,reader,armed=True,grasp_preview=preview).call(args)
    payload=json.loads(worker.call_args.kwargs['input'])
    assert [c['candidate_id'] for c in payload['candidates']]==['p:1','p:0']
    assert '--execute' not in worker.call_args.args[0]
    with patch('openarm_mcp.skill_preparation.subprocess.run') as worker:
        with pytest.raises(AdapterError):SkillPreparation(store,reader,armed=True,grasp_preview=preview).call({**args,'candidate_ids':['other:1']})
    worker.assert_not_called()


def test_approved_interrupted_recovery_only_readmits_remaining_alignment():
    from openarm_mcp.recovery import admission_phase
    stage={'phase':'interrupted','reference_reconciled':True,'interrupted_motion':{'skill':'visual_align'}}
    assert admission_phase(stage,'visual_align')=='approached'
    assert stage['phase']=='interrupted'
    for skill in ('grasp','lift','approach','move_to_observation_pose'):
        assert admission_phase(stage,skill)=='interrupted'
    assert admission_phase({**stage,'reference_reconciled':False},'visual_align')=='interrupted'


def test_same_strategy_search_and_other_camera_stay_local():
    store=Mock();store.get.return_value=snapshot();reader=Mock();reader.prepared_contexts={}
    reader.stage_evidence.current.return_value={'phase':'local','stage_token':'t'}
    reader.call.return_value={'phase':'local','physical_phase':'local','task_context':{'phase':'local','stage_token':'t','visual_assessment':{'camera_name':'d435','target_visible':True},'evidence':{'local_target_visible':True}}}
    primary={'snapshot_id':'a'*32,'preview_id':'p','candidates':[
        {'candidate_id':'p:0','strategy':'oblique'}, {'candidate_id':'p:1','strategy':'oblique'},
        {'candidate_id':'p:2','strategy':'top_down'}],
        'dual_camera_evidence':{'per_camera':{'d415':{'preview_id':'other','candidate_generated':True}}}}
    other={'snapshot_id':'a'*32,'preview_id':'other','candidates':[
        {'candidate_id':'other:0','strategy':'oblique'},{'candidate_id':'other:1','strategy':'top_down'}]}
    preview=SimpleNamespace(previews={'p':(primary,[]),'other':(other,[])})
    failures={'status':'rejected','candidate_results':[{'result':{'error':'compensated_goal_not_reachable'}}]}
    success={'status':'prepared','result':{'skill':'approach','bundle_id':'fresh'}}
    with patch('openarm_mcp.skill_preparation.subprocess.run',side_effect=[
        SimpleNamespace(returncode=0,stdout=json.dumps(failures)),
        SimpleNamespace(returncode=0,stdout=json.dumps(success))]) as worker:
        result=SkillPreparation(store,reader,armed=True,grasp_preview=preview).call(
            request(skill='approach',parent_bundle_id='parent',preview_id='p',candidate_ids=['p:0'],
                    search_scope='task',task_constraints={'strategies':['oblique']}))
    bodies=[json.loads(c.kwargs['input']) for c in worker.call_args_list]
    assert [[c['candidate_id'] for c in p['candidates']] for p in bodies]==[['p:0','p:1'],['other:0']]
    assert all('--execute' not in c.args[0] for c in worker.call_args_list)
    assert result['status']=='prepared' and len(result['local_search_attempts'])==2


def test_compare_no_bundle_and_unconfirmed_blocks(tmp_path,monkeypatch):
    import sys
    from pathlib import Path
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1]/'execution_worker'))
    from task_preparation import comparison_receipt
    report={'comparisons':[{'candidate_id':'a'},{'candidate_id':'b'}]}
    row=comparison_receipt(report,tmp_path)
    assert row['status']=='compared' and len(row['comparisons'])==2
    assert not row['execution_authorized'] and 'bundle_id' not in row
    for fault in [{'bundle_id':'x'}, {'search':{'planning_request_unconfirmed':True}}]:
        row=comparison_receipt({**report,**fault},tmp_path)
        assert row['status']=='rejected' and not row['comparisons']


def test_compare_requires_explicit_approach_choices():
    from openarm_mcp.errors import AdapterError
    import pytest
    with pytest.raises(AdapterError,match='Compare approach'):
        SkillPreparation(Mock(),Mock()).call(request(compare_only=True))


def test_remaining_approach_excludes_compared_and_respects_constraints():
    store=Mock(); store.get.return_value=snapshot()
    reader=Mock(); reader.prepared_contexts={}
    reader.stage_evidence.current.return_value={'phase':'local','stage_token':'t'}
    reader.call.return_value={'phase':'local','physical_phase':'local','task_context':{
        'phase':'local','stage_token':'t','visual_assessment':{'camera_name':'d435','target_visible':True},
        'evidence':{'local_target_visible':True}}}
    rows=[dict(candidate_id='p:'+str(i),strategy=s) for i,s in enumerate(['oblique','oblique','side'])]
    preview=SimpleNamespace(previews={'p':({'snapshot_id':'a'*32,'preview_id':'p','candidates':rows},[])})
    args=request(skill='approach',parent_bundle_id='parent',preview_id='p',search_scope='remaining',
                 task_constraints={'strategies':['oblique']})
    tool=SkillPreparation(store,reader,armed=True,grasp_preview=preview)
    with patch('openarm_mcp.skill_preparation.subprocess.run',return_value=SimpleNamespace(
            returncode=0,stdout='{"status":"rejected"}')) as worker:
        with pytest.raises(AdapterError,match='No previous checks'):
            tool.call(args)
        tool.evaluated[('a'*32,'p')]={'p:0'}
        tool.coverage_constraints[('a'*32,'p')]={'strategies':['oblique']}
        with pytest.raises(AdapterError,match='cannot expand'):
            tool.call({**args,'task_constraints':{'strategies':['side']}})
        args.pop('task_constraints')
        with pytest.raises(AdapterError,match='selected scope'):
            tool.call({**args,'candidate_id':'p:0'})
        worker.assert_not_called()
        tool.call(args)
        assert json.loads(worker.call_args.kwargs['input'])['candidates']==[rows[1]]
        tool.evaluated[('a'*32,'p')].add('p:1')
        assert tool.call(args)['hardware_commands']==0
        worker.assert_called_once()
