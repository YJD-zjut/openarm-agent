"""MCP integration without ROS, subprocess execution or camera connections."""
import asyncio
import pytest
from types import SimpleNamespace
from unittest.mock import Mock
from mcp import types
from openarm_mcp.server import create_server
from openarm_mcp.observation_tools import ObservationTools
from test_observation_tools import MockReader


def test_combined_preparation_execution_preserves_fresh_observation(monkeypatch):
    observations=ObservationTools(reader=MockReader())
    post,_=observations.call('get_robot_snapshot',{'detail':'decision'})
    prepare=Mock(side_effect=[{'status':'prepared','result':{'skill':'visual_align','bundle_id':'new_bundle'}},{'status':'target_review'}])
    monkeypatch.setattr('openarm_mcp.skill_preparation.SkillPreparation.call',prepare)
    execution=SimpleNamespace(armed=True,call=Mock(return_value={
        'status':'succeeded','skill':'visual_align','bundle_id':'new_bundle','task_success':False}))
    from tempfile import TemporaryDirectory
    from pathlib import Path
    from openarm_mcp.attempt_jobs import AttemptJobs
    directory=TemporaryDirectory()
    original=AttemptJobs.__init__
    monkeypatch.setattr(AttemptJobs,'__init__',lambda self,path:original(self,Path(directory.name)))
    reader=SimpleNamespace(stage_evidence=SimpleNamespace(current=lambda snap:{'phase':'approached'}),call=lambda *args:{})
    server=create_server(observations,skill_reader=reader,skill_execution=execution)
    async def run():
        handler=server.get_request_handler('tools/call').handler
        result=await handler(None,types.CallToolRequestParams(name='execute_grasp_attempt',arguments={
            'attempt_id':'a'*32,'skill':'visual_align','snapshot_id':post['snapshot_id'],
            'assessment':{'target_still_applicable':True,'reason':'fixture review'}}))
        for _ in range(200):
            await asyncio.sleep(.01)
            result=await handler(None,types.CallToolRequestParams(name='get_grasp_attempt_status',arguments={'attempt_id':'a'*32}))
            if result.structured_content.get('status')!='running':break
        body=result.structured_content
        assert body['status']=='needs_agent_decision'
        assert body['completed_skills']==['approach','visual_align']
        assert body['stage_result']['post_motion_observation']['snapshot_id']
        assert prepare.call_count==1
        execution.call.assert_called_once_with({'skill':'visual_align','bundle_id':'new_bundle'})
        assert 'revisions' in prepare.call_args.args[0]['assessment']
    asyncio.run(run())


@pytest.mark.parametrize('rejection,expected',[
    ({'status':'rejected','failure_reason':'collision'},'collision'),
    ({'error':{'code':'preview_required','message':'Unknown preview reference.'}},'preview_required'),
    ({'error':{'code':'invalid_arguments','message':'task_constraints; unexpected fields: permitted_face_pairs'}},'invalid_arguments'),
    ({'status':'rejected','error':'original_planning_failed'},'original_planning_failed'),
])
def test_rejected_preparation_never_executes(monkeypatch,rejection,expected):
    observations=ObservationTools(reader=MockReader())
    post,_=observations.call('get_robot_snapshot',{'detail':'decision'})
    monkeypatch.setattr('openarm_mcp.skill_preparation.SkillPreparation.call',
        lambda *args:rejection)
    execution=SimpleNamespace(armed=True,call=Mock())
    from tempfile import TemporaryDirectory
    from pathlib import Path
    from openarm_mcp.attempt_jobs import AttemptJobs
    directory=TemporaryDirectory()
    original=AttemptJobs.__init__
    monkeypatch.setattr(AttemptJobs,'__init__',lambda self,path:original(self,Path(directory.name)))
    reader=SimpleNamespace(stage_evidence=SimpleNamespace(current=lambda snap:{'phase':'local'}),call=lambda *args:{})
    server=create_server(observations,skill_reader=reader,skill_execution=execution)
    async def run():
        handler=server.get_request_handler('tools/call').handler
        result=await handler(None,types.CallToolRequestParams(name='execute_grasp_attempt',arguments={
            'attempt_id':'b'*32,'skill':'approach','snapshot_id':post['snapshot_id'],
            'assessment':{'target_still_applicable':True,'reason':'fixture'}}))
        for _ in range(200):
            await asyncio.sleep(.01)
            result=await handler(None,types.CallToolRequestParams(name='get_grasp_attempt_status',arguments={'attempt_id':'b'*32}))
            if result.structured_content.get('status')!='running':break
        assert result.structured_content['status']=='needs_agent_decision'
        assert result.structured_content['failure_type']==expected
        if isinstance(rejection.get('error'),dict):
            assert result.structured_content['next_step']==rejection['error']['message']
        elif 'error' in rejection:
            assert result.structured_content['next_step']==rejection['error']
        execution.call.assert_not_called()
    asyncio.run(run())


@pytest.mark.parametrize('start_skill,start_phase,expected', [
    ('grasp','aligned',['grasp','lift']),
    ('approach','local',['approach','visual_align','grasp','lift']),
])
def test_real_mcp_entry_runs_grasp_then_lift_with_current_evidence(monkeypatch,tmp_path,start_skill,start_phase,expected):
    """Actual MCP server/orchestrator, mocked camera, preparation and actuator."""
    from copy import deepcopy
    from openarm_mcp.attempt_jobs import AttemptJobs
    observations=ObservationTools(reader=MockReader())
    initial,_=observations.call('get_robot_snapshot',{'detail':'decision'})
    original_init=AttemptJobs.__init__
    monkeypatch.setattr(AttemptJobs,'__init__',lambda self,path:original_init(self,tmp_path))
    phase={'phase':start_phase,'bundle':'initial_parent'}
    calls=[]
    def prepare(self,args):
        calls.append(deepcopy(args))
        return {'status':'prepared','result':{'skill':args['skill'],'bundle_id':args['skill']+'_bundle'}}
    monkeypatch.setattr('openarm_mcp.skill_preparation.SkillPreparation.call',prepare)
    def execute(args):
        phase.update(phase={'approach':'approached','visual_align':'aligned','grasp':'closed','lift':'lifted'}[args['skill']],bundle=args['bundle_id'])
        return {'status':'succeeded','skill':args['skill'],'bundle_id':args['bundle_id'],
                'evidence':{'outcome':{'state':'contact_candidate'}}}
    # Attach legal synthetic fixed-camera occupancy to each NEW post-motion
    # snapshot. This is a fixture, never described as a physical verification.
    original_get=observations.call
    def observe(name,args):
        if name=='get_robot_snapshot' and args.get('reference_bundle_id'):
            frames=deepcopy(observations.store.get(initial['snapshot_id'])['frames'])
            for camera,frame in frames.items():
                frame['source']='robot_bridge'  # synthetic protocol-valid fixture
                frame['robot_evidence']={'tcp_pose':{'source':'fixture FK'},'gripper':{'source':'fixture measured slide'}}
            revision=frames['d415']['revision']
            report={'reference':{'bundle_id':args['reference_bundle_id'],'source':'recorded_current_task_observation',
                'replay':False,'geometry':{'target_id':'red_cube'},
                'conditional_current_tcp_relations':{'d415':{'paired_revision':revision,
                'target_bounds_tcp_m_if_object_unchanged':[[-.025,-.025,-.025],[.025,.025,.025]]}}},
                'camera_evidence':{'d415':{'valid':True,'revision':revision,
                'visible_red_surface':{'touches_image_border':False,
                'tcp_xyz_percentiles_m':[[-.01,-.01,-.01],[0,0,0],[.01,.01,.01]]}}},
                'closure_geometry_review':{'camera_evidence':{'d435':{'two_finger_model_available':True,
                    'target_comparison_if_unchanged':{'negative_side_clearance_mm':10,'positive_side_clearance_mm':10,
                    'pad_xz_interval_overlaps_m':[{'x_overlap':.02,'z_overlap':.02}]*2}}}}}
            sid=observations.store.put(frames,decision_evidence=report)
            return original_get(name,{'snapshot_id':sid,'detail':'decision'})
        return original_get(name,args)
    monkeypatch.setattr(observations,'call',observe)
    reader=SimpleNamespace(stage_evidence=SimpleNamespace(current=lambda snap:{
        'phase':phase['phase'],'stage_token':'fixture_token','receipt':{'bundle_id':phase['bundle']}}),call=lambda *args:{})
    executor=SimpleNamespace(armed=True,call=Mock(side_effect=execute))
    server=create_server(observations,skill_reader=reader,skill_execution=executor)
    async def run():
        handler=server.get_request_handler('tools/call').handler
        result=await handler(None,types.CallToolRequestParams(name='execute_grasp_attempt',arguments={
            'attempt_id':'c'*32,'skill':start_skill,'snapshot_id':initial['snapshot_id'],
            'assessment':{'target_still_applicable':True,'grasp_ready':True,
                          'two_jaw_geometry_verified':True,'concrete_blockers':[],'reason':'fixture Agent review'}}))
        for _ in range(300):
            await asyncio.sleep(.01)
            result=await handler(None,types.CallToolRequestParams(name='get_grasp_attempt_status',arguments={'attempt_id':'c'*32}))
            if result.structured_content.get('status')!='running':break
        body=result.structured_content
        assert [c.args[0]['skill'] for c in executor.call.call_args_list]==expected, body
        assert calls[1]['snapshot_id']!=calls[0]['snapshot_id']
        assert calls[-1]['parent_bundle_id']=='grasp_bundle'
        assert calls[-1]['assessment']['candidate_carry_supported'] is True
        assert calls[-1]['assessment']['grasp_confirmed'] is False
        assert body['automatic_transitions'][-1]['to']=='lift'
        assert len(body['automatic_transitions'])==len(expected)-1
        assert body['completed_skills']==['approach','visual_align','grasp','lift']
        assert body['decision_reason']=='visual_verification_required'
    asyncio.run(run())


def test_controller_stop_is_delivered_as_domain_result(monkeypatch,tmp_path):
    from openarm_mcp.attempt_jobs import AttemptJobs
    observations=ObservationTools(reader=MockReader());post,_=observations.call('get_robot_snapshot',{'detail':'decision'})
    old=AttemptJobs.__init__
    monkeypatch.setattr(AttemptJobs,'__init__',lambda self,path:old(self,tmp_path))
    monkeypatch.setattr('openarm_mcp.skill_preparation.SkillPreparation.call',lambda *a:{'status':'prepared','result':{'bundle_id':'fresh','skill':'approach'}})
    feedback={'failure_type':'feedback_stale','error':'Feedback older than 100ms','moveit_execution':{'success':True},'pose6d_started':True}
    execution=SimpleNamespace(armed=True,call=Mock(return_value={'skill':'approach','bundle_id':'fresh','status':'aborted',
        'failure_reason':'feedback_stale: Feedback older than 100ms','execution_feedback':feedback}))
    reader=SimpleNamespace(stage_evidence=SimpleNamespace(current=lambda snap:{'phase':'local'}),call=lambda *a:{})
    server=create_server(observations,skill_reader=reader,skill_execution=execution)
    async def run():
        handler=server.get_request_handler('tools/call').handler
        await handler(None,types.CallToolRequestParams(name='execute_grasp_attempt',arguments={
            'attempt_id':'f'*32,'skill':'approach','snapshot_id':post['snapshot_id'],
            'assessment':{'target_still_applicable':True,'reason':'fixture'}}))
        for _ in range(200):
            await asyncio.sleep(.01)
            result=await handler(None,types.CallToolRequestParams(name='get_grasp_attempt_status',arguments={'attempt_id':'f'*32}))
            if result.structured_content.get('status')!='running':break
        assert not result.is_error
        body=result.structured_content
        assert body['status']=='stopped' and 'feedback_stale' in body['failure_type'],body
        assert body['skill_receipt']['execution_feedback']['moveit_execution']['success']
    asyncio.run(run())
