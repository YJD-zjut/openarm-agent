"""Actual basic-action dispatcher/geometry; fake ports, no ROS/CAN/robot."""
import asyncio,hashlib,json,sys
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock
import numpy as np
import pytest
from scipy.spatial.transform import Rotation
sys.path[:0]=[str(Path(__file__).resolve().parents[3]/'src'),str(Path(__file__).resolve().parents[1]/'execution_worker')]
from basic_actions import relative_goal,perform
from openarm_mcp.robot_actions import RobotActions,schema
from openarm_mcp.errors import AdapterError
from openarm_mcp.snapshot_store import SnapshotStore


def motion():return {'action':'move_relative','frame':'tcp','translation_m':[.01,0,0],'rotation_vector_rad':[0,0,0],
    'assessment':{'holding_state':'empty','reason':'fixture current evidence'}}


def fixture(tmp_path,monkeypatch,attached=None):
    import basic_actions
    import openarm_mcp.stage_evidence as stage
    monkeypatch.setattr(basic_actions,'MARKER',tmp_path/'no_marker.json')
    monkeypatch.setattr(stage,'GENERAL',basic_actions.MARKER)
    monkeypatch.setattr(stage,'BASE',tmp_path/'skills')
    monkeypatch.setattr(stage,'RECEIPT',tmp_path/'observation.json')
    robot={'driver_pid':99,'actual_q':[0.]*7,'wire_q':[0.]*7,'T_base_tcp':np.eye(4).tolist(),
        'full_joint_state':{'name':['openarm_right_finger_joint1'],'position':[.044]}}
    scene={'robot_state':{'attached_collision_objects':attached or []},'world':{'collision_objects':[]}}
    reader=Mock(side_effect=lambda:deepcopy(robot));backend=SimpleNamespace(read=Mock(side_effect=lambda:deepcopy(scene)))
    port=SimpleNamespace(_prepare_pose=Mock(return_value={'status':'succeeded','bundle':{'plan':'checked_plan'}}),
        motion_start_matches=Mock(return_value=True),revalidate_motion=Mock(return_value={'status':'succeeded'}),
        refresh_motion_start=Mock(return_value={'status':'succeeded','bundle':{'plan':'fresh_plan'}}),
        check_gripper_sweep=Mock(return_value={'status':'succeeded'}))
    port.model=SimpleNamespace(forward=lambda q:np.eye(4))
    port._q=lambda state:(None,np.zeros(7),np.zeros(7))
    actuators=SimpleNamespace(transport=Mock(return_value={'status':'succeeded'}),close=Mock(return_value={'status':'succeeded',
        'evidence':{'outcome':{'state':'contact_candidate'}}}),release=Mock(return_value={'status':'succeeded','evidence':{'state':'opening_sequence_finished'}}))
    return dict(reader=reader,port=port,actuators=actuators,backend=backend,directory=tmp_path,mark=Mock())


def test_relative_transform_pivots_at_tcp_and_uses_current_axes():
    t=np.eye(4);t[:3,:3]=Rotation.from_euler('z',90,degrees=True).as_matrix();t[:3,3]=[1,2,3]
    base=relative_goal(t,[.1,0,0],[.2,0,0],'base')
    tcp=relative_goal(t,[.1,0,0],[.2,0,0],'tcp')
    assert np.allclose(base[:3,3],[1.1,2,3]) and np.allclose(tcp[:3,3],[1,2.1,3])
    assert np.allclose(base[:3,:3],Rotation.from_rotvec([.2,0,0]).as_matrix()@t[:3,:3])
    assert np.allclose(tcp[:3,:3],t[:3,:3]@Rotation.from_rotvec([.2,0,0]).as_matrix())
    assert not np.allclose(base[:3,:3],tcp[:3,:3])
    with pytest.raises(ValueError):relative_goal(t,[float('nan'),0,0],[0,0,0],'tcp')


def test_relative_intent_from_real_model_fk():
    from controllers.serial_chain_kinematics import SerialChainKinematics
    root=Path(__file__).resolve().parents[3]
    model=SerialChainKinematics.from_urdf_file(root/'generated/v10_bimanual_stock_gravity.urdf','right')
    t=model.forward([0.]*7);goal=relative_goal(t,[0,0,.02],[0,0,0],'tcp')
    assert np.allclose(goal[:3,3]-t[:3,3],t[:3,2]*.02)
    assert np.allclose(goal[:3,:3],t[:3,:3])


def test_stage_independent_real_prepare_and_actuator_dispatch(tmp_path,monkeypatch):
    kw=fixture(tmp_path,monkeypatch);out=perform(motion(),**kw)
    assert out['status']=='succeeded' and out['motion_attempted']
    kw['port']._prepare_pose.assert_called_once();kw['port'].revalidate_motion.assert_called_once()
    kw['actuators'].transport.assert_called_once();kw['mark'].assert_called_once()
    assert not out['object_grasp_confirmed']


def test_changed_measured_start_replans_same_fixed_goal(tmp_path,monkeypatch):
    kw=fixture(tmp_path,monkeypatch);kw['port'].motion_start_matches.return_value=False
    out=perform(motion(),**kw)
    kw['port'].refresh_motion_start.assert_called_once()
    assert kw['actuators'].transport.call_args.args[0]['plan']=='fresh_plan'
    assert out['status']=='succeeded'


def test_collision_rejection_never_sends_or_marks_motion(tmp_path,monkeypatch):
    kw=fixture(tmp_path,monkeypatch);kw['port'].revalidate_motion.return_value={'status':'failed','error':'path_collision'}
    out=perform(motion(),**kw)
    assert not out['motion_attempted'];kw['mark'].assert_not_called();kw['actuators'].transport.assert_not_called()


def test_current_attachment_kept_through_general_motion(tmp_path,monkeypatch):
    attachment={'link_name':'openarm_right_hand_tcp','object':{'id':'held_object'},'touch_links':['existing_touch_link']}
    kw=fixture(tmp_path,monkeypatch,[attachment]);req=motion();req['assessment']['holding_state']='holding'
    out=perform(req,**kw)
    assert out['attached_objects_after']==[attachment]
    assert out['attached_object_ids_before']==['held_object']
    assert not hasattr(kw['backend'],'apply')  # no added exemptions or scene deletion


def test_carried_object_without_geometry_requires_real_scene(tmp_path,monkeypatch):
    kw=fixture(tmp_path,monkeypatch);req=motion();req['assessment']['holding_state']='candidate'
    out=perform(req,**kw)
    assert out['failure_type']=='carried_geometry_missing';kw['actuators'].transport.assert_not_called()


@pytest.mark.parametrize('command',['open','close','release'])
def test_independent_gripper_feedback_never_grasp_truth(tmp_path,monkeypatch,command):
    kw=fixture(tmp_path,monkeypatch);req={'action':'gripper','gripper_command':command,
        'assessment':{'holding_state':'empty','reason':'clear fixture','ready_to_close':True,'concrete_blockers':[]}}
    out=perform(req,**kw)
    assert out['status']=='succeeded' and not out['object_grasp_confirmed']
    assert out['actual_after']['full_joint_state']['position']==[.044] # actual reader, not target or inferred jaw gap
    kw['port'].check_gripper_sweep.assert_called_once()
    if command=='close':assert out['gripper_outcome']=='contact_candidate'
    else:
        kw['actuators'].release.assert_called_once()
        assert out['gripper_outcome']=='opening_sequence_finished'


@pytest.mark.parametrize('command',['open','release'])
def test_release_keeps_attachment_until_actual_perception_reconciles(tmp_path,monkeypatch,command):
    a={'link_name':'openarm_right_hand_tcp','object':{'id':'held'}}
    kw=fixture(tmp_path,monkeypatch,[a]);req={'action':'gripper','gripper_command':command,'assessment':{'holding_state':'holding','reason':'release intended'}}
    out=perform(req,**kw)
    assert out['release_pending'] and out['attached_objects_after']==[a] and not out['task_success']


def test_disarmed_and_bad_arguments_never_start_worker(monkeypatch):
    store=SnapshotStore();action=RobotActions(store)
    run=Mock();monkeypatch.setattr('openarm_mcp.robot_actions.subprocess.run',run)
    assert action.call(motion())['failure_type']=='execution_not_armed'
    bad=motion();bad['arm']='left'
    with pytest.raises(AdapterError):action.call(bad)
    bad=motion();bad['translation_m']=[float('inf'),0,0]
    with pytest.raises(AdapterError):action.call(bad)
    run.assert_not_called()


def test_real_mcp_basic_tool_no_graph_phase_and_no_duplicate(monkeypatch,tmp_path):
    from mcp import types
    from openarm_mcp.server import create_server
    from openarm_mcp.attempt_jobs import AttemptJobs
    from openarm_mcp.observation_tools import ObservationTools
    from test_observation_tools import MockReader
    original=AttemptJobs.__init__
    monkeypatch.setattr(AttemptJobs,'__init__',lambda self,path:original(self,tmp_path))
    obs=ObservationTools(reader=MockReader());obs.call('get_robot_snapshot',{})
    action=SimpleNamespace(armed=True,call=Mock(return_value={'status':'succeeded','motion_attempted':True,'actual_tcp':np.eye(4).tolist()}))
    # No skill_reader at all: general actions do not need a red-cube graph.
    server=create_server(obs,skill_execution=SimpleNamespace(armed=True),robot_actions=action)
    async def run():
        tools=(await server.get_request_handler('tools/list').handler(None,None)).tools
        assert {'execute_robot_action','get_operation_status','get_grasp_attempt_status'}.issubset(t.name for t in tools)
        handler=server.get_request_handler('tools/call').handler
        await handler(None,types.CallToolRequestParams(name='execute_robot_action',arguments=motion()))
        final=await handler(None,types.CallToolRequestParams(name='get_grasp_attempt_status',arguments={}))
        neutral=await handler(None,types.CallToolRequestParams(name='get_operation_status',arguments={}))
        assert neutral.structured_content['attempt_id']==final.structured_content['attempt_id']
        assert final.structured_content['operation_number']==1
        assert final.structured_content['post_motion_observation']['snapshot_id']
        assert sum(c.type=='image' for c in final.content)==2
        duplicate=await handler(None,types.CallToolRequestParams(name='execute_robot_action',arguments=motion()))
        assert duplicate.structured_content['operation_number']==1
        assert sum(c.type=='image' for c in duplicate.content)==2
        assert 'data:image' not in json.dumps(duplicate.structured_content)
        action.call.assert_called_once()
    asyncio.run(run())


def test_general_receipt_invalidates_old_grasp_binding(monkeypatch,tmp_path):
    import openarm_mcp.stage_evidence as stage
    general=tmp_path/'general.json';receipt=tmp_path/'observation.json';retained=tmp_path/'retained.json'
    base=tmp_path/'skills';folder=base/'general_fixture';folder.mkdir(parents=True)
    (folder/'result.json').write_text(json.dumps({'status':'succeeded'}))
    retained.write_text(json.dumps({'driver_pid':99}));manifest=tmp_path/'generated/stage3_gripper_measured_start_v2_20261130/staging/manifest.json'
    manifest.parent.mkdir(parents=True);manifest.write_text(json.dumps({'library':'test_library'}))
    receipt.write_text(json.dumps({'completed_unix_ns':1}))
    marker={'status':'succeeded','started_unix_ns':2,'completed_unix_ns':3,'driver_pid':99,'bundle_id':folder.name,
        'result_sha256':hashlib.sha256((folder/'result.json').read_bytes()).hexdigest(),
        'retained_sha256':hashlib.sha256(retained.read_bytes()).hexdigest()}
    general.write_text(json.dumps(marker))
    for name,value in [('GENERAL',general),('RECEIPT',receipt),('RETAINED',retained),('BASE',base),('ROOT',tmp_path)]:monkeypatch.setattr(stage,name,value)
    original=Path.read_text
    def read(path,*a,**kw):return 'test_library' if str(path)=='/proc/99/maps' else original(path,*a,**kw)
    monkeypatch.setattr(Path,'read_text',read)
    evidence=stage.StageEvidence().current({'frames':{'d415':{'components':{'image':{'received_unix_ns':4}}}}})
    assert evidence['phase']=='general' and 'grasp_candidate' not in evidence['evidence']
    old=stage.StageEvidence().current({'frames':{'d415':{'components':{'image':{'received_unix_ns':1}}}}})
    assert old['snapshot_incompatible']
    marker['status']='unknown'
    (folder/'result.json').write_text(json.dumps({'status':'unknown'}))
    marker['result_sha256']=hashlib.sha256((folder/'result.json').read_bytes()).hexdigest()
    general.write_text(json.dumps(marker))
    assert stage.StageEvidence().current()['phase']=='unknown'
    receipt.write_text(json.dumps({'completed_unix_ns':10}))
    assert stage.StageEvidence().general() is None # later real original receipt supersedes old generic marker


def test_both_finger_sweep_reuses_original_collision_checks(monkeypatch,tmp_path):
    from task_runtime.moveit_port import MoveItPlanningPort
    p=object.__new__(MoveItPlanningPort);p.settings={'opening_samples':3,'opening_target_m':.044}
    msg=SimpleNamespace(name=['arm','openarm_right_finger_joint1','openarm_right_finger_joint2'],position=[1.,.044,.044])
    p._q=lambda state:(msg,np.zeros(7),np.zeros(7));samples=[]
    def valid(q,current):
        samples.append(list(current.position))
        return {'valid':current.position[1]>.02,'contacts':[['finger','obstacle']]}
    p._valid=valid
    checked=p.check_gripper_sweep({},.012)
    assert checked['status']=='failed' and checked['error']=='closing_sweep_collision'
    assert checked['evidence']['contacts']==[['finger','obstacle']]
    assert samples[-1][1]==pytest.approx(.012) and samples[-1][2]==pytest.approx(.012)
    assert msg.position==[1.,.044,.044]


def test_unknown_execution_keeps_original_active_lock(tmp_path):
    from openarm_mcp.attempt_jobs import AttemptJobs
    from mcp import types
    async def run():
        jobs=AttemptJobs(tmp_path)
        async def op():return types.CallToolResult(content=[],structured_content={'status':'unknown','motion_attempted':True})
        first=jobs.start_or_get(None,op);await jobs.wait(seconds=1)
        assert (tmp_path/'active.json').exists()
        with pytest.raises(AdapterError):jobs.start('e'*32,op)
        assert jobs.start_or_get(None,op,after_operation=1)['attempt_id']==first['attempt_id']
    asyncio.run(run())


def test_relative_reference_is_bound_to_planner_selected_sample(tmp_path,monkeypatch):
    kw=fixture(tmp_path,monkeypatch)
    old=kw['reader'].side_effect
    def read():
        robot=old();robot['T_base_tcp'][0][3]=.5
        return robot
    kw['reader'].side_effect=read
    out=perform(motion(),**kw)
    assert out['relative_reference']['tcp'][0][3]==0
    assert out['goal_tcp'][0][3]==pytest.approx(.01) # not .51 from the other-time CAN FK
    assert out['actual_before']['T_base_tcp'][0][3]==.5 # original sample is retained, never overwritten


def test_direct_basic_worker_records_real_dispatch_and_rejects_replay(tmp_path,monkeypatch):
    import basic_actions
    import openarm_mcp.task_evidence as evidence
    base=tmp_path/'skills';monkeypatch.setattr(basic_actions,'BASE',base)
    monkeypatch.setattr(basic_actions,'MARKER',tmp_path/'general.json')
    monkeypatch.setattr(evidence,'load',lambda ref:({'frames':{'d415':{'source':'robot_bridge'}}},tmp_path))
    calls=[]
    def hardware(request,directory,mark,snapshot):
        calls.append(1);mark({'driver_pid':99},{'robot_state':{'attached_collision_objects':[]}})
        return {'status':'succeeded','motion_attempted':True,'actual_after':{'full_joint_state':{
            'name':['openarm_right_finger_joint1'],'position':[.026]}},'gripper_outcome':'contact_candidate','object_grasp_confirmed':False}
    monkeypatch.setattr(basic_actions,'hardware',hardware)
    identity='general_'+'a'*32
    out=basic_actions.run(identity,{'request':motion(),'snapshot_reference':{}},execute=True)
    assert out['status']=='succeeded' and out['gripper_feedback']['slide_positions_m']==[.026]
    assert not out['object_grasp_confirmed']
    assert (base/identity/'mcp_execution_claim.json').exists()
    with pytest.raises(FileExistsError):basic_actions.run(identity,{'request':motion(),'snapshot_reference':{}},execute=True)
    assert calls==[1]


def test_armed_adapter_uses_only_fixed_worker_and_bound_evidence(monkeypatch):
    store=SnapshotStore();sid=store.put({'d415':{'source':'robot_bridge','revision':'fixture'}})
    monkeypatch.setattr('openarm_mcp.task_evidence.persist',lambda snap:{'snapshot_id':snap['snapshot_id'],'directory':'fixed_evidence'})
    def command(argv,**kw):
        assert argv[:4]==['/usr/bin/python3',str(Path(__file__).resolve().parents[1]/'execution_worker/runner.py'),'--skill','robot_action']
        assert argv[-1]=='--execute'
        assert kw.get('shell',False) is False
        payload=json.loads(kw['input']);assert payload['snapshot_reference']['snapshot_id']==sid
        assert payload['request']['translation_m']==[.01,0,0]
        return SimpleNamespace(returncode=0,stdout=json.dumps({'status':'succeeded','motion_attempted':True,
            'bundle_id':argv[-2],'action':'move_relative','motion_completed':True}))
    run=Mock(side_effect=command);monkeypatch.setattr('openarm_mcp.robot_actions.subprocess.run',run)
    out=RobotActions(store,armed=True).call(motion())
    assert out['status']=='succeeded';run.assert_called_once()


def test_actual_runner_routes_basic_action_without_graph(monkeypatch,capsys):
    import io,runner,basic_actions
    monkeypatch.setattr(runner,'preparation_environment',Mock())
    worker=Mock(return_value={'status':'validated_fixture','motion_attempted':False})
    monkeypatch.setattr(basic_actions,'run',worker)
    monkeypatch.setattr(sys,'argv',['runner','--skill','robot_action','--bundle-id','general_'+'d'*32,'--execute'])
    monkeypatch.setattr(sys,'stdin',io.StringIO(json.dumps({'request':motion(),'snapshot_reference':{}})))
    runner.main()
    assert json.loads(capsys.readouterr().out)['status']=='validated_fixture'
    worker.assert_called_once()
    assert worker.call_args.kwargs=={'execute':True}


@pytest.mark.parametrize('action',['move_relative','open','release'])
def test_fixed_camera_bracket_is_not_payload_and_stays_in_scene(tmp_path,monkeypatch,action):
    root=Path(__file__).resolve().parents[3]
    bracket=json.loads((root/'config/scene/measured_20261130.json').read_text())['protected']['right_d435_bracket_envelope']['value']
    kw=fixture(tmp_path,monkeypatch,[bracket])
    req=motion() if action=='move_relative' else {'action':'gripper','gripper_command':action,
        'assessment':{'holding_state':'empty','reason':'empty jaws with fixed wrist camera'}}
    out=perform(req,**kw)
    assert out['status']=='succeeded' and not out['release_pending']
    assert out['attached_object_ids_before']==[]
    assert kw['mark'].call_args.args[1]['robot_state']['attached_collision_objects']==[bracket]
    assert kw['backend'].read()['robot_state']['attached_collision_objects']==[bracket]


def test_bracket_does_not_supply_missing_payload_geometry(tmp_path,monkeypatch):
    bracket={'link_name':'openarm_right_hand','object':{'id':'right_d435_bracket_envelope'}}
    kw=fixture(tmp_path,monkeypatch,[bracket]);req=motion();req['assessment']['holding_state']='candidate'
    out=perform(req,**kw)
    assert out['failure_type']=='carried_geometry_missing'
    kw['actuators'].transport.assert_not_called()


def test_new_task_identity_cannot_bypass_existing_unknown_stage(tmp_path,monkeypatch):
    kw=fixture(tmp_path,monkeypatch)
    monkeypatch.setattr('openarm_mcp.stage_evidence.StageEvidence.current',lambda self:{
        'phase':'unknown','requires_reference_reconciliation':True})
    result=perform(motion(),**kw)
    assert result['failure_type']=='actual_stage_unconfirmed' and not result['motion_attempted']
    kw['port']._prepare_pose.assert_not_called();kw['actuators'].transport.assert_not_called()


def test_handoff_and_pose_logs_are_distinct_with_same_stage_index(tmp_path,monkeypatch):
    from task_runtime.subprocess_adapter import ExistingCommand
    command=ExistingCommand(tmp_path,tmp_path/'logs')
    calls=[]
    def run(argv,**kw):
        calls.append(argv)
        result.write_text('{"success":true}')
        return SimpleNamespace(returncode=0)
    monkeypatch.setattr('task_runtime.subprocess_adapter.subprocess.run',run)
    context={'request':{'request_id':'fixture'},'results':[]}
    for stage in ('handoff','pose'):
        result=tmp_path/stage/'result.json';result.parent.mkdir()
        assert command.run(['fixture'],result,context=context)['status']=='succeeded'
    assert len(list((tmp_path/'logs').glob('*.log')))==2 and len(calls)==2
    with pytest.raises(FileExistsError):
        command.run(['fixture'],result,context=context)
    assert len(calls)==2


def test_partial_execution_error_is_not_lost_in_basic_action_result(tmp_path,monkeypatch):
    kw=fixture(tmp_path,monkeypatch)
    kw['actuators'].transport.return_value={'status':'unknown','evidence':{
        'error':'correction_collision_check_timeout','active_stage':'prepare_pose6d',
        'partial_motion_possible':True,'completed_execution_stages':['moveit','retained_reference_handoff']}}
    out=perform(motion(),**kw)
    assert out['failure_type']=='correction_collision_check_timeout'
    assert out['status']=='unknown' and out['motion_attempted'] and not out['motion_completed']
    assert out['execution_feedback']['evidence']['completed_execution_stages']==['moveit','retained_reference_handoff']


def test_flat_model_contract_keeps_strict_action_validation_before_job(tmp_path,monkeypatch):
    from openarm_mcp.robot_actions import model_schema
    from openarm_mcp.server import create_server
    from openarm_mcp.attempt_jobs import AttemptJobs
    from openarm_mcp.observation_tools import ObservationTools
    from test_observation_tools import MockReader
    from mcp import types
    exposed=model_schema()
    assert 'allOf' not in exposed
    assert exposed['properties']['action']['type']=='string'
    assert exposed['properties']['translation_m']['items']['type']=='number'
    assert 'metres' in exposed['properties']['translation_m']['description']
    assert 'radians' in exposed['properties']['rotation_vector_rad']['description']
    original=AttemptJobs.__init__
    monkeypatch.setattr(AttemptJobs,'__init__',lambda self,path:original(self,tmp_path))
    obs=ObservationTools(reader=MockReader());obs.call('get_robot_snapshot',{})
    action=SimpleNamespace(armed=True,call=Mock())
    server=create_server(obs,skill_execution=SimpleNamespace(armed=True),robot_actions=action)
    async def check():
        handler=server.get_request_handler('tools/call').handler
        for change in ('missing_frame','mixed_gripper'):
            request=motion()
            if change=='missing_frame':request.pop('frame')
            else:request['gripper_command']='open'
            r=await handler(None,types.CallToolRequestParams(name='execute_robot_action',arguments=request))
            assert r.structured_content['dispatch_state']=='not_dispatched'
        action.call.assert_not_called()
        assert not (tmp_path/'active.json').exists()
    asyncio.run(check())


@pytest.mark.parametrize('outcome,expected',[('contact_or_empty_close_unconfirmed','succeeded'),('contact_candidate','needs_agent_decision')])
def test_unconfirmed_empty_close_is_not_unknown_motion_but_candidate_is_not_overridden(tmp_path,monkeypatch,outcome,expected):
    kw=fixture(tmp_path,monkeypatch)
    marker={'status':'succeeded','driver_pid':99,'started_unix_ns':1,'completed_unix_ns':2}
    monkeypatch.setattr('openarm_mcp.stage_evidence.StageEvidence.general_record',lambda self,*a:(marker,{'gripper_outcome':outcome}))
    monkeypatch.setattr('openarm_mcp.stage_evidence.StageEvidence.current',lambda self:{'phase':'general','receipt':marker})
    snapshot={'frames':{c:{'source':'robot_bridge','components':{'image':{'received_unix_ns':3}}} for c in ('d415','d435')}}
    out=perform(motion(),snapshot=snapshot,**kw)
    assert out['status']==expected
    if outcome=='contact_candidate':
        assert out['failure_type']=='carried_geometry_missing';kw['actuators'].transport.assert_not_called()
    else:kw['actuators'].transport.assert_called_once()


def test_graph_only_stop_reports_independent_actions_without_authorizing_them(tmp_path,monkeypatch):
    from mcp import types
    from openarm_mcp.server import create_server
    from openarm_mcp.attempt_jobs import AttemptJobs
    from openarm_mcp.observation_tools import ObservationTools
    from openarm_mcp.skill_reader import SkillReader
    from test_observation_tools import MockReader
    original=AttemptJobs.__init__
    monkeypatch.setattr(AttemptJobs,'__init__',lambda self,path:original(self,tmp_path))
    obs=ObservationTools(reader=MockReader());snapshot,_=obs.call('get_robot_snapshot',{})
    frames=obs.store.get(snapshot['snapshot_id'])['frames']
    for frame in frames.values():frame['source']='robot_bridge'  # Isolated fixture, no hardware reader.
    snapshot['snapshot_id']=obs.store.put(frames)
    stage=SimpleNamespace(current=lambda *a:{'phase':'general','evidence':{'general_action_completed':True},'stage_token':'fixture','stage_origin':'guarded_general_action_not_a_grasp_stage'})
    reader=SkillReader(obs.store,stage_evidence=stage)
    action=SimpleNamespace(armed=True,call=Mock())
    server=create_server(obs,skill_reader=reader,skill_execution=SimpleNamespace(armed=True),robot_actions=action)
    async def check():
        handler=server.get_request_handler('tools/call').handler
        r=await handler(None,types.CallToolRequestParams(name='get_available_skills',arguments={'snapshot_id':snapshot['snapshot_id']}))
        b=r.structured_content
        assert b['capability_scope']=='grasp_action_evidence_only_not_global_robot_state_machine'
        assert not next(s for s in b['skills'] if s['name']=='move_to_observation_pose')['available']
        assert b['independent_actions']['registered'] and not b['independent_actions']['graph_phase_required']
        assert b['independent_actions']['admission']=='not_checked_by_this_graph_query'
        assert not b['execution_authorized'];action.call.assert_not_called()
    asyncio.run(check())


@pytest.mark.parametrize('reply',['invalid JSON','[]','{}','wrong_id','incomplete','nan'])
def test_worker_receipt_failure_is_unknown_never_retried(monkeypatch,reply):
    store=SnapshotStore()
    store.put({'d415':{'source':'robot_bridge','revision':'fixture'}})
    monkeypatch.setattr('openarm_mcp.task_evidence.persist',lambda _: {})
    def command(argv,**kw):
        data=dict(bundle_id=argv[-2],action='move_relative',motion_attempted=True,
                  motion_completed=True,status='succeeded')
        if reply=='wrong_id':data['bundle_id']='general_'+'a'*32
        elif reply=='incomplete':data['motion_completed']=False
        elif reply=='nan':data['actual_tcp']=float('nan')
        else:return SimpleNamespace(returncode=0,stdout=reply)
        return SimpleNamespace(returncode=0,stdout=json.dumps(data))
    run=Mock(side_effect=command)
    monkeypatch.setattr('openarm_mcp.robot_actions.subprocess.run',run)
    out=RobotActions(store,armed=True).call(motion())
    assert out['status']=='unknown' and out['partial_motion_possible']
    assert out['bundle_id']==run.call_args.args[0][-2]
    run.assert_called_once()


@pytest.mark.parametrize('raw,code,status',[
    ('{"ok":true,"outcome":{"retained_target_replaced":true,"state":"contact_candidate"}}',0,'succeeded'),
    ('{"ok":true,"outcome":{"retained_target_replaced":true,"state":"contact_or_empty_close_unconfirmed"}}',0,'succeeded'),
    ('{"ok":true,"outcome":{"retained_target_replaced":false,"state":"contact_candidate"}}',0,'unknown'),
    ('{"ok":true}',0,'unknown'),('{"ok":true}',1,'unknown'),
    ('{"success":true,"ok":true}',-9,'unknown'),
    ('{"ok":true,"guard_fault":{}}',0,'aborted'),
    ('{"ok":true,"guard_fault":"stop"}',1,'aborted'),
    ('{"ok":true,"finger_final_m":NaN}',0,'unknown'),
    ('truncated',0,'unknown')])
def test_closure_exit_evidence(tmp_path,monkeypatch,raw,code,status):
    from task_runtime.subprocess_adapter import ExistingCommand
    cmd=ExistingCommand(tmp_path,tmp_path/'logs')
    def fake(argv,**kw):
        folder=Path(argv[argv.index('--output')+1])
        folder.mkdir()
        (folder/'outcome.json').write_text(raw)
        return SimpleNamespace(returncode=code)
    run=Mock(side_effect=fake)
    monkeypatch.setattr('task_runtime.subprocess_adapter.subprocess.run',run)
    ctx={'request':{'request_id':'fixture'},'results':[]}
    result=cmd.closure({'decision':'test'},ctx)
    assert result['status']==status
    if status=='succeeded':
        assert result['verdict']==json.loads(raw)['outcome']['state']
    else:
        assert 'verdict' not in result
    with pytest.raises(FileExistsError):
        cmd.closure({'decision':'test'},ctx)
    run.assert_called_once()


def test_maintenance_cannot_overlap_dispatch(tmp_path):
    from openarm_mcp.attempt_jobs import AttemptJobs
    from scene.protected import verify
    jobs=AttemptJobs(tmp_path/'attempts')
    with jobs.scene_access() as allowed:
        assert allowed
        with pytest.raises(RuntimeError,match='scene_in_use'):
            verify(Mock(),tmp_path,restore=True)
    (jobs.directory/'scene_maintenance.json').write_text('{}')
    with jobs.scene_access() as allowed:
        assert not allowed
