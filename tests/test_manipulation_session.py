"""Workflow integration, real scene lifecycle, crash/reply loss, stale state.
All actuator effects are explicit simulation. Never imports/starts ROS nodes.
"""
from copy import deepcopy
import json
from pathlib import Path
import pytest
from task_runtime.session import Journal, TaskSession
from task_runtime.executor import SkillExecutor, operation
from task_runtime.decider import decision_payload
from task_runtime.replay import build_replay, ScriptedDecider

ROOT=Path(__file__).resolve().parents[1]
SCENE=ROOT/'baselines/20261130_agent_grasp_lift_v1/snapshot/project/logs/agent_lift_20261130_01/scene_readback.json'


def test_full_task_seven_decisions_and_same_identity(tmp_path):
    session,sim,scene=build_replay(tmp_path,SCENE)
    result=session.run(max_decisions=12)
    assert result['state']['phase']=='COMPLETE'
    assert len(session.decider.calls)==7
    assert sim.calls.count('open')==sim.calls.count('close')==sim.calls.count('release')==1
    assert sim.calls.index('open')<sim.calls.index('pregrasp')<sim.calls.index('final_approach')<sim.calls.index('close')
    assert sim.calls.index('verify_grasp')<sim.calls.index('transport')<sim.calls.index('release')<sim.calls.index('verify_place')
    oid=result['state']['goal']['object_id']
    assert sum(o['id']==oid for o in scene.scene['world']['collision_objects'])==1
    assert not any(o['object']['id']==oid for o in scene.scene['robot_state']['attached_collision_objects'])
    assert result['state']['objects'][oid]['placement_confirmed'] is True
    session.journal.close()


def test_no_agent_call_inside_unfinished_grasp_macro(tmp_path):
    session,sim,_=build_replay(tmp_path,SCENE)
    session.step(); assert len(session.decider.calls)==1
    original=sim.result
    def check(name,**kwargs):
        if name in ('validate_grasp','open','pregrasp','final_approach','close'):
            assert len(session.decider.calls)==2
        return original(name,**kwargs)
    sim.result=check
    session.step();assert session.journal.state()['phase']=='GRASP_CANDIDATE'
    assert not session.journal.state()['objects'][session.journal.state()['goal']['object_id']]['grasp_confirmed']


def test_ambiguous_grasp_does_not_attach_or_transport(tmp_path):
    session,sim,scene=build_replay(tmp_path,SCENE);sim.confirm_grasp=False
    session.step();session.step();r=session.step()
    assert r['status']=='uncertain' and session.journal.state()['phase']=='GRASP_CANDIDATE'
    assert 'transport' not in sim.calls
    oid=session.journal.state()['goal']['object_id']
    assert any(o['id']==oid for o in scene.scene['world']['collision_objects'])
    assert not any(o['object']['id']==oid for o in scene.scene['robot_state']['attached_collision_objects'])


def test_ambiguous_place_keeps_release_candidate_not_success(tmp_path):
    session,sim,scene=build_replay(tmp_path,SCENE);sim.confirm_place=False
    for _ in range(7):session.step()
    state=session.journal.state();oid=state['goal']['object_id']
    assert state['phase']=='RELEASE_CANDIDATE'
    assert state['objects'][oid]['placement_confirmed'] is False
    assert any(o['object']['id']==oid for o in scene.scene['robot_state']['attached_collision_objects'])
    assert not any(o['id']==oid for o in scene.scene['world']['collision_objects'])


@pytest.mark.parametrize('failed_operation',['open','pregrasp','final_approach','close'])
def test_original_guard_abort_stops_remaining_macro(tmp_path,failed_operation):
    session,sim,_=build_replay(tmp_path,SCENE);session.step();sim.fail_at=failed_operation
    result=session.step()
    assert result['status']=='aborted';assert sim.calls[-1]==failed_operation
    assert session.journal.state()['phase']=='INTERRUPTED'
    assert 'grasp' not in session.choices(session.journal.state())
    assert session.choices(session.journal.state())==('observe_global','observe_local','stop')


def test_timeout_after_command_is_unknown_and_not_resubmitted(tmp_path):
    session,sim,_=build_replay(tmp_path,SCENE);session.step();counter=[]
    def lost_reply(bundle,ctx):counter.append('command');raise TimeoutError('reply_lost')
    sim.open=lost_reply
    result=session.step();rid=result['request']['request_id']
    assert result['status']=='unknown' and session.journal.state()['pending_request']==rid
    assert session.step()['status']=='unresolved'
    session.recover();assert counter==['command']
    assert session.journal.state()['phase']=='EXECUTION_UNKNOWN'


def test_restart_after_claim_never_calls_execute_again(tmp_path):
    j=Journal(tmp_path,{'object_id':'cube'});j.observe({'revision':'f1','robot':{}})
    req={'request_id':'r1','skill':'prepare_grasp','parameters':{},'expected_version':j.state()['version'],
         'phase':'OBSERVE','goal':j.state()['goal']};j.claim(req);j.close()
    class Exec:
        calls=0
        def execute(self,*a):raise AssertionError('resubmission')
        def status(self,rid):self.calls+=1;return {'status':'succeeded','artifacts':{'bundle':'finished'}}
    class Observer:
        def capture(self,**kw):return {'revision':'f2','robot':{}}
    j=Journal(tmp_path);e=Exec();s=TaskSession(j,Observer(),None,e)
    state=s.recover();assert state['phase']=='GRASP_PREPARED' and state['pending_request'] is None
    assert e.calls==1 and state['artifacts']['bundle']=='finished'


def test_duplicate_request_is_cached_not_executed(tmp_path):
    j=Journal(tmp_path,{'object_id':'cube'});calls=[]
    executor=SkillExecutor(j,{'prepare_grasp':lambda r,s:[operation('plan',lambda ctx:(calls.append(1) or {'status':'succeeded'}))]})
    request={'request_id':'one','skill':'prepare_grasp'}
    one=executor.execute(request,{});two=executor.execute(request,{})
    assert one==two and calls==[1]


def test_two_sessions_cannot_claim_concurrent_actions(tmp_path):
    a=Journal(tmp_path,{'object_id':'cube'});b=Journal(tmp_path);a.observe({'revision':'f1'})
    req={'request_id':'one','expected_version':a.state()['version']};a.claim(req)
    with pytest.raises(ValueError,match='unresolved'):b.claim({**req,'request_id':'two'})


def test_missing_new_detection_keeps_historical_geometry_with_source(tmp_path):
    j=Journal(tmp_path,{'object_id':'cube'});j.observe({'revision':'f1','object_updates':{'cube':{'pose':[1,2,3],'source_revision':'f1'}}})
    j.observe({'revision':'f2','available':True,'object_updates':{}})
    assert j.state()['objects']['cube']=={'pose':[1,2,3],'source_revision':'f1'}
    assert j.state()['observation']['revision']=='f2'


def test_new_prompt_has_current_finger_and_stage_not_fixed_history(tmp_path):
    session,sim,_=build_replay(tmp_path,SCENE);session.step();session.step();state=session.journal.state()
    payload=decision_payload(state,session.choices(state))
    assert payload['phase']=='GRASP_CANDIDATE' and payload['current_robot']['finger_slide_m']==.026
    assert 'near closed' not in json.dumps(payload)


def test_failed_new_observation_not_reported_as_fresh(tmp_path):
    session,sim,_=build_replay(tmp_path,SCENE);session.collect()
    class Broken:
        def capture(self,**kw):raise OSError('camera_failed')
    old=session.journal.state()['observation']['revision'];session.observer=Broken();session.collect()
    state=session.journal.state();assert state['observation']['available'] is False
    assert state['observation']['revision']!=old


def test_void_session_preserves_data_and_never_runs(tmp_path):
    session,sim,_=build_replay(tmp_path,SCENE);session.step();count=len(sim.calls)
    session.journal.void('user_invalidated_trial');assert session.step()['status']=='void'
    assert len(sim.calls)==count
    assert session.journal.db.execute('SELECT count(*) FROM events').fetchone()[0]>0


def test_disarmed_executor_never_calls_motor_operation(tmp_path):
    j=Journal(tmp_path,{'object_id':'cube'});calls=[]
    executor=SkillExecutor(j,{'grasp':lambda r,s:[operation('open',lambda ctx:calls.append(1),side_effect=True)]})
    result=executor.execute({'request_id':'one','skill':'grasp'},j.state())
    assert result['error']=='hardware_adapter_disarmed' and not calls


def test_unconfirmed_verify_result_never_completes(tmp_path):
    session,sim,_=build_replay(tmp_path,SCENE);session.step();session.step()
    assert session.normalize('verify_grasp',{'status':'succeeded'})['status']=='uncertain'


def test_resume_completed_task_has_no_duplicate_physical_operations(tmp_path):
    session,sim,_=build_replay(tmp_path,SCENE);session.run(max_decisions=12);session.journal.close()
    resumed,sim2,scene=build_replay(tmp_path,SCENE)
    assert resumed.run(max_decisions=12)['state']['phase']=='COMPLETE'
    assert sim2.calls==[]


def test_real_pose_adapter_uses_existing_chain_once(tmp_path):
    from task_runtime.executor import FrozenPoseOperation
    from test_moveit_pose6d_chain import Hooks
    hooks=Hooks();goal=__import__('numpy').eye(4)
    op=FrozenPoseOperation(lambda ctx:hooks,lambda ctx:goal,lambda ctx:tmp_path/'pose')
    result=op({'request':{'request_id':'pose-one'},'results':[]})
    assert result['status']=='succeeded'
    assert hooks.calls==['preflight','moveit','feedback','handoff','prepare','correct','observe','assess']


def test_lost_reply_can_be_resolved_by_status_only(tmp_path):
    session,sim,_=build_replay(tmp_path,SCENE);session.step();calls=[]
    def lost(bundle,ctx):calls.append('open');raise TimeoutError('lost')
    sim.open=lost;result=session.step();rid=result['request']['request_id']
    session.executor.status_resolver=lambda request_id:{'status':'aborted','error':'confirmed_existing_guard'}
    resumed=session.recover()
    assert resumed['phase']=='INTERRUPTED' and resumed['pending_request'] is None
    assert calls==['open']


def test_archived_rgbd_sidecars_decode_without_http(tmp_path):
    from task_runtime.evidence import ArchivedRGBDObserver
    source=ROOT/'baselines/20261130_agent_grasp_lift_v1/snapshot/project/results/agent_restart_20261130_1796009473715929446/after_completed_closure'
    observer=ArchivedRGBDObserver(tmp_path,[source]);e=observer.capture()
    assert e['source']=='archived_RGBD_NOT_live' and e['available']
    for camera in ('d415','d435'):
        f=e['frames'][camera]
        assert Path(f['image']).read_bytes().startswith(b'\xff\xd8')
        assert Path(f['depth']).stat().st_size==640*480*4


def test_real_adapter_does_not_assume_driver_identity_from_an_old_file(tmp_path):
    from task_runtime.subprocess_adapter import ExistingActuators
    class Commands:
        directory=tmp_path
        def pose(self,prepared,ctx):return {'status':'succeeded'}
    reader=lambda:{'driver_pid':9876,'controllers':{'right_joint_trajectory_controller':'active','right_forward_position_controller':'inactive'},'retained':[1]*7}
    a=ExistingActuators(Commands(),reader,lambda *a:{'status':'succeeded'})
    result=a.transport({}, {'request':{'request_id':'new'},'results':[]})
    assert result['robot']['driver_pid']==9876 and result['robot']['retained']==[1]*7


def test_result_metadata_uses_current_session_pid_not_stale_legacy(tmp_path):
    from types import SimpleNamespace
    from execution.runtime_identity import recording_driver
    stale=tmp_path/'old.json';stale.write_text(json.dumps({'driver_pid':111}))
    assert recording_driver(SimpleNamespace(driver_pid=222),stale)==222
    assert recording_driver(SimpleNamespace(),stale)==111
    stale.unlink()
    assert recording_driver(SimpleNamespace(driver_pid=222),stale)==222


def test_failed_model_call_does_not_dispatch_or_retry(tmp_path):
    session,sim,_=build_replay(tmp_path,SCENE)
    class Broken:
        def decide(self,*args):raise TimeoutError('api_timeout')
    session.decider=Broken();result=session.run(max_decisions=10)
    assert len(result['trace'])==1 and result['trace'][0]['status']=='decision_failed'
    assert not sim.calls and session.journal.state()['pending_request'] is None


def test_incomplete_real_provider_binding_never_falls_back_to_mock(tmp_path):
    from task_runtime.wiring import build_openarm_session
    with pytest.raises(ValueError,match='providers_not_connected'):
        build_openarm_session(tmp_path,{},root=ROOT,planner=object(),verifier=object(),
            scenes=object(),runtime_reader=lambda:{},correction=lambda *a:None,
            decision_backend=object(),hardware_enabled=False)
    assert not (tmp_path/'session.sqlite').exists()


def test_resume_release_candidate_keeps_scene_and_robot_provenance(tmp_path):
    session,sim,_=build_replay(tmp_path,SCENE)
    for _ in range(6):session.step()
    state=session.journal.state();assert state['phase']=='RELEASE_CANDIDATE'
    object_pose=state['robot']['mock_object_pose'];session.journal.close()
    resumed,sim2,scene=build_replay(tmp_path,SCENE)
    assert sim2.object_pose.tolist()==object_pose
    result=resumed.run(max_decisions=2)
    assert result['state']['phase']=='COMPLETE'
    assert sim2.calls==['verify_place']


def test_existing_agent_entry_runs_whole_task_without_legacy_mock_fallback(tmp_path):
    from openarm_agent.agent import run_manipulation
    session,sim,_=build_replay(tmp_path,SCENE)
    result=run_manipulation(session,max_decisions=12)
    assert result['state']['phase']=='COMPLETE'
    assert len(session.decider.calls)==7


def test_existing_skill_graph_exposes_session_choices(tmp_path):
    from openarm_agent.skill_graph import manipulation_choices
    session,_,_=build_replay(tmp_path,SCENE)
    assert manipulation_choices(session.journal.state())==session.choices(session.journal.state())


def test_void_during_macro_does_not_dispatch_remaining_steps(tmp_path):
    session,sim,_=build_replay(tmp_path,SCENE);session.step();old=sim.open
    def cancel_after_open(bundle,ctx):
        result=old(bundle,ctx);session.journal.void('operator_cancelled');return result
    sim.open=cancel_after_open;result=session.step()
    assert result['status']=='uncertain' and sim.calls[-1]=='open'
    assert 'pregrasp' not in sim.calls and 'close' not in sim.calls
    assert session.step()['status']=='void'


def test_failed_observation_retains_feedback_with_its_old_provenance(tmp_path):
    session,sim,_=build_replay(tmp_path,SCENE);session.collect();old=session.journal.state()['robot_provenance']
    class Broken:
        def capture(self,**kwargs):raise OSError('offline')
    session.observer=Broken();session.collect();state=session.journal.state()
    assert state['robot_provenance']==old
    assert state['observation']['revision']!=old['revision']
    assert decision_payload(state,session.choices(state))['robot_feedback_provenance']==old


def test_real_verifier_binds_agent_verdict_to_actual_evidence_revision(tmp_path):
    from task_runtime.verification import SessionVisionVerifier
    session,sim,_=build_replay(tmp_path,SCENE);session.step();session.step();state=session.journal.state()
    v=SessionVisionVerifier(sim.scenes,tcp_link='openarm_right_hand_tcp',touch_links=['openarm_right_hand'])
    stale={'assessment':{'revision':'old','verdict':'confirmed','evidence_used':['RGBD'],'object_between_fingers':True}}
    assert v.grasp(state,stale)['verdict']=='uncertain'
    fresh=deepcopy(stale);fresh['assessment']['revision']=state['observation']['revision']
    r=v.grasp(state,fresh)
    assert r['verdict']=='confirmed' and r['evidence']['base_tcp']==state['robot']['T_base_tcp']


def test_real_place_verifier_never_uses_desired_pose_as_observed_pose(tmp_path):
    from task_runtime.verification import SessionVisionVerifier
    session,sim,_=build_replay(tmp_path,SCENE);state=session.journal.state();session.collect();state=session.journal.state()
    v=SessionVisionVerifier(sim.scenes,tcp_link='openarm_right_hand_tcp',touch_links=[])
    assessment={'revision':state['observation']['revision'],'verdict':'confirmed','evidence_used':['RGBD'],
        'object_left_gripper':True,'object_in_target_region':True,'object_supported':True}
    assert v.place(state,{'assessment':assessment})['verdict']=='uncertain'
    state['observation']['observed_objects']={state['goal']['object_id']:deepcopy(sim.cube)}
    r=v.place(state,{'assessment':assessment});assert r['verdict']=='confirmed'
    assert r['evidence']['observed_object']==sim.cube


def test_original_closing_admission_can_return_boundary_without_repeating_motion(tmp_path):
    session,sim,_=build_replay(tmp_path,SCENE);session.step();original=sim.close;count=[]
    def close(bundle,ctx):
        if not ctx['request']['parameters'].get('grasp_ready'):
            return {'status':'uncertain','error':'closing_admission_required',
                    'artifacts':{'grasp_stage':'AT_CLOSING_REGION'}}
        count.append('close');return original(bundle,ctx)
    sim.close=close
    result=session.step();assert result['status']=='uncertain'
    assert sim.calls.count('open')==sim.calls.count('pregrasp')==sim.calls.count('final_approach')==1
    class Ready:
        def decide(self,state,choices):return {'skill':'grasp','parameters':{'grasp_ready':True,'concrete_blockers':[]}}
    session.decider=Ready();result=session.step()
    assert result['status']=='succeeded' and count==['close']
    assert sim.calls.count('open')==sim.calls.count('pregrasp')==sim.calls.count('final_approach')==1


def test_complete_planning_port_creates_nonexecuting_bundles(tmp_path, monkeypatch):
    pytest.importorskip('urdf_parser_py')
    from types import SimpleNamespace
    import numpy as np
    from controllers.serial_chain_kinematics import SerialChainKinematics
    from task_runtime.moveit_port import MoveItPlanningPort
    model=SerialChainKinematics.from_urdf_file(ROOT/'generated/v10_bimanual_stock_gravity.urdf','right')
    raw=json.loads(SCENE.read_text())['robot_state']['joint_state']
    actual=np.array([raw['position'][raw['name'].index(n)] for n in model.joint_names])
    class Port(MoveItPlanningPort):
        def _q(self,state):
            msg=SimpleNamespace(name=[*model.joint_names,'openarm_right_finger_joint1'],position=[*actual,.01])
            return msg,actual,actual.copy()
        def _valid(self,q,msg):return {'valid':True,'contacts':[]}
        def _plan(self,msg,wire,target):
            return {'status':'succeeded','plan':{'planning_only':True,'error_code':1,
                'joint_names':list(model.joint_names),'points':[
                  {'positions':list(wire),'time_from_start_s':0.,'velocities':[0.]*7,'accelerations':[0.]*7},
                  {'positions':list(target),'time_from_start_s':4.,'velocities':[0.]*7,'accelerations':[0.]*7}]}}
    settings=dict(motion_seconds=8,opening_target_m=.044,opening_samples=3,joint_goal_tolerance_rad=1e-5,
        allowed_planning_time_s=10.,planning_attempts=1,velocity_scaling=.15,acceleration_scaling=.1,
        collision_sample_spacing_rad=.01,service_timeout_s=4.,planning_timeout_s=25.,opening_duration_s=3.,opening_steps=20)
    from unittest.mock import Mock
    from task_runtime import moveit_port
    solve = Mock(wraps=moveit_port.bounded_reference)
    monkeypatch.setattr(moveit_port, 'bounded_reference', solve)
    port=Port(None,model,tmp_path,settings);t=model.forward(actual).tolist()
    result=port.prepare_grasp_candidate({'observation':{'revision':'fixture'}},
        {'key_tcp_poses':{'pregrasp':t,'grasp':t}},0)
    assert result['status']=='succeeded'
    assert solve.call_count == 2
    bundle=result['bundle'];review=json.load(open(bundle['pregrasp']['review']))
    assert review['trajectory_and_correction_authorized'] is False
    assert bundle['final_approach']['goal']==t


def test_planner_stops_after_first_complete_candidate_and_bundle_is_serializable(tmp_path):
    from task_runtime.planning import SessionPlanner
    session,sim,_=build_replay(tmp_path,SCENE);state=session.journal.state()
    class Geometry:
        def grasp(self,state,params):return {'status':'preview','revision':'fresh','candidates':[0,1,2]},deepcopy(sim.cube)
    class Port:
        def __init__(self):self.calls=[]
        def prepare_grasp_candidate(self,state,candidate,index):
            self.calls.append(index)
            if index==0:return {'status':'failed','error':'fixture_collision'}
            return {'status':'succeeded','bundle':{'candidate_id':str(index),'ranking_cost':index}}
    port=Port();planner=SessionPlanner(Geometry(),sim.scenes,port)
    result=planner.prepare_grasp(state,{})
    assert result['status']=='succeeded' and port.calls==[0,1]
    json.dumps(result)  # bundle alternatives must not contain a self reference
