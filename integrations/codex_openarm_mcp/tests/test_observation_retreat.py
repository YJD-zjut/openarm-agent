"""Offline recovery geometry, admission and MCP parameter tests. No robot I/O."""
import importlib.util,json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import numpy as np
import pytest
from openarm_mcp.skill_execution import ROOT,SkillExecution
from openarm_mcp.skill_preparation import SkillPreparation
from openarm_mcp.snapshot_store import SnapshotStore
from openarm_mcp.errors import AdapterError
from openarm_agent.skill_graph import grasp_cycle_choices


def worker():
    import sys
    sys.path.insert(0,str(ROOT/'integrations/codex_openarm_mcp/execution_worker'))
    p=ROOT/'integrations/codex_openarm_mcp/execution_worker/observation_retreat.py'
    s=importlib.util.spec_from_file_location('retreat_test',p);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m


def candidate():
    g=np.eye(4);g[:3,3]=[1.,2.,.4];p=g.copy();p[:3,3]+=[.02,0,.08]
    return {'key_tcp_poses':{'pregrasp':p.tolist(),'grasp':g.tolist()}}


@pytest.mark.parametrize('mode,delta',[('support_normal',[0,0,float(np.hypot(.02,.08))]),('reverse_approach',[.02,0,.08])])
def test_goal_uses_current_actual_pose_and_geometric_clearance_not_old_xyz(mode,delta):
    actual=np.eye(4);actual[:3,3]=[.31,-.08,.36];before=actual.copy()
    goal,e=worker().derive_goal(actual,candidate(),[0,0,1],mode)
    np.testing.assert_allclose(goal[:3,3],actual[:3,3]+delta)
    np.testing.assert_array_equal(goal[:3,:3],actual[:3,:3]);np.testing.assert_array_equal(actual,before)
    assert e['orientation_unchanged'] and not np.allclose(goal[:3,3],[1,2,.48])


def test_clearance_must_depart_support_plane():
    c=candidate();c['key_tcp_poses']['pregrasp']=c['key_tcp_poses']['grasp']
    with pytest.raises(ValueError,match='no_support_departure'):worker().derive_goal(np.eye(4),c,[0,0,1],'support_normal')


@pytest.mark.parametrize('phase',['global','local','closed','lifted','unknown','interrupted'])
def test_no_recovery_from_closed_or_unknown_physical_stage(phase):
    with pytest.raises(ValueError):worker().require_stage({'phase':phase,'stage_token':'t','receipt':{'bundle_id':'p'}},'p')


def test_receipt_binding_and_preclosure_graph():
    w=worker();stage={'phase':'aligned','stage_token':'t','receipt':{'bundle_id':'p'}}
    w.require_stage(stage,'p')
    with pytest.raises(ValueError):w.require_stage(stage,'old')
    facts={'recovery_requested':True,'actual_state_fresh':True,'closure_state':'open','retreat_path_reviewed':True}
    assert 'retreat_for_observation' in grasp_cycle_choices('aligned',facts)
    assert 'grasp' not in grasp_cycle_choices('aligned',facts)
    facts['retreat_path_reviewed']=False
    assert 'retreat_for_observation' not in grasp_cycle_choices('aligned',facts)


def test_measured_opening_reuses_original_bound():
    state={'full_joint_state':{'name':['openarm_right_finger_joint1'],'position':[.0438]},'motor_feedback':{'8':{'q':-1.04}},'wire_feedback':{'8':{'q':-1.04}}}
    assert worker().current_open(state,{'robot':state})['opening_commands']==0
    bad={**state,'motor_feedback':{'8':{'q':-.8}}}
    with pytest.raises(ValueError,match='gripper_changed'):worker().current_open(bad,{'robot':state})


def test_contradicted_old_target_can_prepare_retreat_without_becoming_true():
    store=SnapshotStore();sid=store.put({c:{'source':'robot_bridge','revision':c+':r','valid':True} for c in ('d415','d435')})
    reader=SimpleNamespace(stage_evidence=SimpleNamespace(current=lambda *a:{'phase':'aligned','receipt':{'bundle_id':'p'}}),
        call=lambda *a:{'task_context':{'visual_assessments':{'d415':{'target_visible':True}}}},prepared_contexts={})
    prep=SkillPreparation(store,reader,armed=True)
    args={'skill':'retreat_for_observation','snapshot_id':sid,'assessment':{'revisions':{c:c+':r' for c in ('d415','d435')},'target_still_applicable':False,'reason':'target displaced'}}
    with patch('openarm_mcp.task_evidence.persist',return_value={'snapshot_id':sid}),patch('openarm_mcp.skill_preparation.subprocess.run',return_value=SimpleNamespace(returncode=0,stdout='{"status":"rejected","failure_reason":"path_collision"}')) as run:
        body=prep.call(args);payload=json.loads(run.call_args.kwargs['input'])
        assert payload['assessment']['target_still_applicable'] is False
        assert payload['retreat_mode']=='support_normal' and body['status']=='rejected'
        assert '--prepare' in run.call_args.args[0] and '--execute' not in run.call_args.args[0]
    with pytest.raises(AdapterError):SkillPreparation(store,reader,armed=False).call(args)


def test_execution_default_remains_disarmed_and_rejects_model_coordinates():
    with patch('openarm_mcp.skill_execution.subprocess.run',return_value=SimpleNamespace(returncode=0,stdout='{"status":"validated_not_executed"}')) as run:
        SkillExecution().call({'skill':'retreat_for_observation','bundle_id':'new_bundle'})
        assert '--execute' not in run.call_args.args[0]
    with pytest.raises(AdapterError):SkillExecution().call({'skill':'retreat_for_observation','bundle_id':'new_bundle','distance':.05})


def test_side_pregrasp_clearance_can_generate_upward_observation_retreat():
    c=candidate();c['key_tcp_poses']['pregrasp'][2][3]=c['key_tcp_poses']['grasp'][2][3]
    goal,_=worker().derive_goal(np.eye(4),c,[0,0,1],'support_normal')
    assert goal[2,3]==pytest.approx(.02)


def test_producer_reuses_original_pose_port_keeps_bracket_and_requires_new_receipt(tmp_path,monkeypatch):
    import sys,hashlib
    from copy import deepcopy
    from unittest.mock import Mock
    from scene.manager import pose
    from openarm_mcp.stage_evidence import StageEvidence
    from controllers.serial_chain_kinematics import SerialChainKinematics
    from task_runtime.runtime_reader import PassiveRuntimeReader
    from task_runtime.moveit_port import MoveItPlanningPort
    from scene.ros_backend import MoveItSceneBackend
    w=worker();monkeypatch.setattr(w,'ROOT',tmp_path);monkeypatch.setattr(w,'A',tmp_path/'adapter');monkeypatch.setattr(w,'BASE',tmp_path/'skills')
    config=tmp_path/'config/scene/measured_20261130.json';config.parent.mkdir(parents=True)
    protected=json.loads((ROOT/'config/scene/measured_20261130.json').read_text())['protected'];config.write_text(json.dumps({'protected':protected}))
    parent=w.BASE/'parent';(parent/'execution').mkdir(parents=True)
    c=candidate();spec=parent/'continuation.json';spec.write_text(json.dumps({'candidate':c}))
    (parent/'bundle.json').write_text(json.dumps({'driver_pid':123,'continuation':True,'sha256':{'continuation':hashlib.sha256(spec.read_bytes()).hexdigest()}}))
    actual={'driver_pid':123,'actual_q':[0]*7,'wire_q':[0]*7,
        'full_joint_state':{'name':['openarm_right_finger_joint1'],'position':[.0438]},
        'motor_feedback':{'8':{'q':-1.04}},'wire_feedback':{'8':{'q':-1.04}},
        'controllers':{'right_joint_trajectory_controller':'inactive','right_forward_position_controller':'active'}}
    (parent/'execution/result.json').write_text(json.dumps({'status':'succeeded','robot':actual}))
    stage={'phase':'aligned','stage_token':'t','receipt':{'bundle_id':'parent'}}
    monkeypatch.setattr(StageEvidence,'current',lambda *a:deepcopy(stage))
    model=SimpleNamespace(forward=lambda q:np.eye(4));monkeypatch.setattr(SerialChainKinematics,'from_urdf_file',lambda *a:model)
    reader=Mock(return_value=actual)
    import task_runtime.runtime_reader as rr
    monkeypatch.setattr(rr,'PassiveRuntimeReader',lambda *a,**k:reader)
    scene={'world':{'collision_objects':[protected['front_table']['value']]},'robot_state':{'attached_collision_objects':[protected['right_d435_bracket_envelope']['value']]}}
    class Backend:
        def read(self):return deepcopy(scene)
        def apply(self,diff):
            scene['world']['collision_objects']=[scene['world']['collision_objects'][0],diff['world']['collision_objects'][0]]
            return True
    import scene.ros_backend as rb
    monkeypatch.setattr(rb,'MoveItSceneBackend',lambda *a,**k:Backend())
    import task_runtime.moveit_port as mp
    calls=[]
    class Port:
        def __init__(self,*a,**k):pass
        def _prepare_pose(self,state,goal,revision):
            calls.append((state,goal,revision));files={}
            for name,data in [('plan',{'planning_only':True,'error_code':1}),('goal',{'key_tcp_poses':{'target':goal}}),('review',{})]:
                p=tmp_path/(name+'.json');p.write_text(json.dumps(data));files[name]=str(p)
            return {'status':'succeeded','bundle':files}
    monkeypatch.setattr(mp,'MoveItPlanningPort',Port)
    fake=SimpleNamespace(init=lambda:None,create_node=lambda name:SimpleNamespace(destroy_node=lambda:None),shutdown=lambda:None)
    monkeypatch.setitem(sys.modules,'rclpy',fake)
    monkeypatch.setattr('openarm_mcp.task_evidence.bind',lambda *a:None)
    payload={'skill':'retreat_for_observation','parent_bundle_id':'parent','snapshot':{'snapshot_id':'s','frames':{'d435':{'revision':'w'}}},
        'snapshot_reference':{},'retreat_target_surface':{'normal_base':[0,0,1],'major_axis_base':[1,0,0],'top_center_base_m':[.3,-.1,.35]}}
    result=w.prepare(payload)
    assert result['status']=='prepared',result
    assert len(calls)==1 and result['hardware_commands']==0
    assert reader.close.call_count==1
    assert scene['robot_state']['attached_collision_objects']==[protected['right_d435_bracket_envelope']['value']]
    directory=w.BASE/result['result']['bundle_id'];manifest=json.loads((directory/'bundle.json').read_text())
    assert manifest['skill']=='retreat_for_observation' and manifest['phase']=='aligned'
    w.validate_execution(directory,manifest)
    stage['stage_token']='changed'
    with pytest.raises(ValueError,match='reference_changed'):w.validate_execution(directory,manifest)


def test_meter_scale_depth_extent_rejected_not_clipped_or_published():
    w=worker();bad=[[.301,-.169,-3.295],[2.162,.067,.332]]
    with pytest.raises(ValueError,match='extent_inconsistent'):w.cube_surface_bounds(bad)
    assert bad==[[.301,-.169,-3.295],[2.162,.067,.332]]
    w.cube_surface_bounds([[.3,-.1,.3],[.34,-.06,.35]])
    with pytest.raises(ValueError,match='extent_inconsistent'):
        w.cube_surface_bounds([[.3,-.1,.3],[.6,-.06,.35]])


def test_both_failed_trials_raw_camera_bounds_rejected():
    # Size checks against saved real bounds; no robot or scene backend used.
    w=worker()
    for name in ('retreat_ba67f79ca2464f7ca658910d7b9183e4','retreat_f9b053e8fcbb4c65a94851a02aa378e3'):
        evidence=json.loads((ROOT/'integrations/codex_openarm_mcp/runtime/preparation'/name/'occupancy.json').read_text())
        for row in evidence['cameras']:
            with pytest.raises(ValueError,match='extent_inconsistent'):w.cube_surface_bounds(row['bounds_m'])


def test_invalid_raw_occupancy_rejects_before_scene_update(tmp_path,monkeypatch):
    import zlib
    from unittest.mock import Mock
    w=worker();frames={}
    bad=[[.3,-.1,-3.3],[2.16,.07,.33]]
    for c in ('d415','d435'):
        (tmp_path/(c+'.rgb.jpg')).write_bytes(b'fixture')
        (tmp_path/(c+'.depth.f32.zlib')).write_bytes(zlib.compress(b'fixture'))
        frames[c]={'revision':c+':r'}
    monkeypatch.setattr('openarm_mcp.task_evidence.load',lambda ref:({'snapshot_id':'s','frames':frames},tmp_path))
    monkeypatch.setattr('openarm_mcp.grasp_preview.GraspPreview',lambda *a:None)
    fake=SimpleNamespace(camera_analysis=lambda frame:({'visible_red_surface':{'base_xyz_bounds_m':bad}},None))
    monkeypatch.setattr('openarm_mcp.decision_evidence.DecisionEvidence',lambda *a:fake)
    apply=Mock();monkeypatch.setattr('scene.manager.SceneManager.update_world',apply)
    with pytest.raises(ValueError,match='fresh_target_depth_occupancy_invalid'):w.occupancy({})
    apply.assert_not_called()
