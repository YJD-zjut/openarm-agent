"""No ROS/hardware: real frozen scene replay plus failure-injected backend."""
import copy
import json
from pathlib import Path
import numpy as np
import pytest
from scipy.spatial.transform import Rotation
from scene.manager import SceneManager, pose
from planning.prepare_place import prepare_place, ee_pose_for_object_pose, attached_object_pose
from execution.pick_place_session import PickPlaceSession, verify_place

ROOT = Path(__file__).resolve().parents[1]


class MemoryScene:
    def __init__(self):
        self.scene=json.loads((ROOT/'logs/agent_lift_20261130_01/scene_readback.json').read_text())
        self.ignore=False; self.calls=0
    def read(self): return copy.deepcopy(self.scene)
    def apply(self,diff):
        self.calls+=1
        if self.ignore: return True
        for obj in diff.get('world',{}).get('collision_objects',[]):
            target=self.scene['world']['collision_objects']
            target[:]=[x for x in target if x['id']!=obj['id']]
            if obj['operation']==0:target.append(copy.deepcopy(obj))
        for obj in diff.get('robot_state',{}).get('attached_collision_objects',[]):
            target=self.scene['robot_state']['attached_collision_objects']
            target[:]=[x for x in target if x['object']['id']!=obj['object']['id']]
            if obj['object']['operation']==0:target.append(copy.deepcopy(obj))
        return True


def make_scene(tmp_path):
    backend=MemoryScene(); scene=backend.read()
    protected={o['id']:{'location':'world','value':o} for o in scene['world']['collision_objects'] if o['id']=='front_table'}
    protected.update({a['object']['id']:{'location':'attached','value':a} for a in scene['robot_state']['attached_collision_objects']})
    manager=SceneManager(backend,tmp_path/'state.json',protected)
    cube=next(o for o in scene['world']['collision_objects'] if o['id']=='current_target_red_cube')
    manager.update_world(cube,revision='r1')
    return backend,manager,cube,protected


def attach(manager,cube):
    tcp=np.eye(4); obj=np.eye(4);obj[:3,3]=[.01,.02,.03]
    manager.grasp_candidate(cube['id'],tcp,obj,evidence_revision='r1')
    manager.attach(cube['id'],grasp_confirmed=True,evidence_revision='r2',link_name='openarm_right_hand_tcp',touch_links=['openarm_right_hand'])


def test_frozen_world_attached_release_roundtrip_and_reload(tmp_path):
    b,m,c,p=make_scene(tmp_path); static=copy.deepcopy(p)
    attach(m,c)
    assert c['id'] not in {x['id'] for x in b.scene['world']['collision_objects']}
    assert sum(x['object']['id']==c['id'] for x in b.scene['robot_state']['attached_collision_objects'])==1
    m=SceneManager(b,tmp_path/'state.json',p); assert m.records[c['id']]['state']=='ATTACHED'
    m.release_candidate(c['id'])
    with pytest.raises(ValueError):m.confirm_release(c['id'],c,evidence_revision='r3',released=None,in_region=True)
    assert m.records[c['id']]['state']=='RELEASE_CANDIDATE'
    m.confirm_release(c['id'],c,evidence_revision='r3',released=True,in_region=True)
    assert m.records[c['id']]['state']=='WORLD';assert p==static
    m.remove_world(c['id']);assert m.records[c['id']]['state']=='REMOVED'
    m._check_protected(b.read())


def test_ack_without_readback_leaves_reconcile_required(tmp_path):
    b,m,c,_=make_scene(tmp_path);b.ignore=True;c['pose']['position']['x']+=.1
    with pytest.raises(RuntimeError,match='readback'):m.update_world(c,revision='r2')
    assert m.records[c['id']]['state']=='RECONCILE_REQUIRED'
    with pytest.raises(ValueError):m.update_world(c,revision='r3')


def test_duplicates_and_static_overwrite_rejected(tmp_path):
    b,m,c,p=make_scene(tmp_path)
    with pytest.raises(ValueError,match='protected'):m.update_world(p['front_table']['value'],revision='x')
    b.scene['world']['collision_objects'].append(copy.deepcopy(c))
    with pytest.raises(RuntimeError,match='duplicate'):m.update_world(c,revision='x')


def test_object_tcp_formula_nontrivial_rotation():
    rng=np.random.default_rng(42)
    for _ in range(100):
        obj=np.eye(4);local=np.eye(4)
        obj[:3,:3]=Rotation.random(random_state=rng).as_matrix();obj[:3,3]=rng.normal(size=3)
        local[:3,:3]=Rotation.random(random_state=rng).as_matrix();local[:3,3]=rng.normal(size=3)
        assert np.allclose(attached_object_pose(ee_pose_for_object_pose(obj,local),local),obj)


def test_tilted_support_and_region_fit():
    x,y=np.meshgrid(np.linspace(-.12,.12,20),np.linspace(-.12,.12,20))
    points=np.c_[x.ravel(),y.ravel(),(.32+.1*x).ravel()]
    kw=dict(object_dimensions=[.05]*3,tcp_object=np.eye(4),heading_base=[1,0,0],support_normal_hint=[0,0,1],clearance_m=0,preplace_offset_m=.08,revision='visual-r1')
    r=prepare_place(points,**kw)
    assert r['status']=='preview' and not r['execution_authorized']
    assert r['support_rms_m']<1e-12
    assert np.allclose(np.asarray(r['base_tcp'])[:3,3],np.asarray(r['support_center_base_m'])+.025*np.asarray(r['support_normal_base']))
    small=points.copy();small[:,:2]*=.05
    assert prepare_place(small,**kw)['status']=='observe'


def test_uncertain_place_never_detaches_and_default_execution_no_io(tmp_path):
    b,m,c,_=make_scene(tmp_path);attach(m,c);m.release_candidate(c['id'])
    session=PickPlaceSession(tmp_path/'task',m)
    def forbidden():raise AssertionError('hardware called')
    assert session.execute_pose('transport',forbidden,np.eye(4),'r1')['motion_commands']==0
    e={'revision':'r3','rgbd_evidence':['depth.npy'],'object_left_gripper':True,'object_in_target_region':True,'object_supported':None}
    assert session.finish_place(c['id'],c,e)['result']=='uncertain'
    assert m.records[c['id']]['state']=='RELEASE_CANDIDATE'
    e['object_supported']=True
    assert session.finish_place(c['id'],c,e)['result']=='confirmed'
    assert m.records[c['id']]['state']=='WORLD'
    assert verify_place({'gripper_open':True})['result']=='uncertain'


def test_legacy_alias_does_not_create_second_cube(tmp_path):
    b,m,c,p=make_scene(tmp_path)
    old=copy.deepcopy(c);old['id']='lifted_red_block';b.scene['world']['collision_objects'].append(old)
    m=SceneManager(b,tmp_path/'state.json',p,aliases={'lifted_red_block':c['id']})
    before=b.calls
    with pytest.raises(RuntimeError,match='duplicate'):m.update_world(c,revision='r2')
    assert b.calls==before


def test_ros_message_roundtrip_without_any_services(tmp_path):
    # ROS serialization test only; no node, service, publisher or hardware I/O.
    pytest.importorskip('moveit_msgs.msg')
    from moveit_msgs.msg import PlanningScene
    from rosidl_runtime_py.set_message import set_message_fields
    from rosidl_runtime_py.convert import message_to_ordereddict
    from scene.ros_backend import ros_fields
    b,m,c,_=make_scene(tmp_path);attach(m,c)
    msg=PlanningScene()
    set_message_fields(msg,ros_fields({'is_diff':True,'robot_state':{'is_diff':True,
        'attached_collision_objects':[m.records[c['id']]['attachment']]}}))
    returned=dict(message_to_ordereddict(msg))
    from scene.manager import attachment_geometry,equivalent
    assert equivalent(attachment_geometry(returned['robot_state']['attached_collision_objects'][0]),
                      attachment_geometry(m.records[c['id']]['attachment']))


def test_offset_candidate_must_remain_inside_observed_region():
    x,y=np.meshgrid(np.linspace(-.1,.1,16),np.linspace(-.1,.1,16))
    points=np.c_[x.ravel(),y.ravel(),np.full(x.size,.32)]
    kw=dict(object_dimensions=[.05]*3,tcp_object=np.eye(4),heading_base=[1,0,0],support_normal_hint=[0,0,1],clearance_m=0,preplace_offset_m=.08,revision='fixture')
    shifted=prepare_place(points,center_uv_m=[.04,-.03],**kw)
    assert shifted['status']=='preview'
    assert np.allclose(np.array(shifted['base_object'])[:3,3],[.04,-.03,.345])
    assert prepare_place(points,center_uv_m=[.09,0],**kw)['status']=='observe'


def test_quaternion_double_cover_readback_and_readonly_reconciliation(tmp_path):
    from scene.manager import geometry,equivalent
    b,m,c,_=make_scene(tmp_path)
    opposite=copy.deepcopy(c)
    for k in 'xyzw':opposite['pose']['orientation'][k]*=-1
    assert equivalent(geometry(opposite),geometry(c))
    wrong=copy.deepcopy(opposite);wrong['pose']['position']['x']+=.01
    assert not equivalent(geometry(wrong),geometry(c))
    m.records[c['id']]={'state':'RECONCILE_REQUIRED','intended':{'state':'WORLD','object':opposite,'revision':'r2'}}
    before=b.calls
    assert m.reconcile(c['id'])['state']=='WORLD'
    assert b.calls==before


def test_candidate_carry_keeps_success_unconfirmed_and_no_touch_allowance(tmp_path):
    b,m,c,p=make_scene(tmp_path)
    m.grasp_candidate(c['id'],np.eye(4),np.eye(4),evidence_revision='r1')
    before=b.calls
    with pytest.raises(ValueError):m.attach_candidate(c['id'],contact_candidate=True,geometry_supported=False,evidence_revision='r2',link_name='openarm_right_hand_tcp')
    assert b.calls==before
    r=m.attach_candidate(c['id'],contact_candidate=True,geometry_supported=True,evidence_revision='r2',link_name='openarm_right_hand_tcp')
    assert r['grasp_confirmed'] is False and r['attachment_evidence_status']=='candidate_planning_hypothesis'
    assert r['attachment']['touch_links']==[]
    assert not any(o['id']==c['id'] for o in b.read()['world']['collision_objects'])
    assert sum(a['object']['id']==c['id'] for a in b.read()['robot_state']['attached_collision_objects'])==1
    m._check_protected(b.read())


def test_candidate_touch_scope_rejects_hand_bracket_and_table(tmp_path):
    b,m,c,_=make_scene(tmp_path)
    m.grasp_candidate(c['id'],np.eye(4),np.eye(4),evidence_revision='r1')
    for link in ('front_table','openarm_right_hand','right_d435_bracket_envelope'):
        with pytest.raises(ValueError,match='opposing_fingers_only'):
            m.attach_candidate(c['id'],contact_candidate=True,geometry_supported=True,evidence_revision='r2',link_name='openarm_right_hand_tcp',touch_links=[link])
    r=m.attach_candidate(c['id'],contact_candidate=True,geometry_supported=True,evidence_revision='r2',link_name='openarm_right_hand_tcp',touch_links=['openarm_right_left_finger','openarm_right_right_finger'])
    assert not r['grasp_confirmed'] and len(r['attachment']['touch_links'])==2


def test_rejected_service_with_exact_applied_scene_reconciles_without_repeat(tmp_path):
    backend,manager,cube,_=make_scene(tmp_path)
    original=backend.apply
    def partial_reply(diff):
        original(diff)
        return False
    backend.apply=partial_reply
    before=backend.calls
    result=manager.update_world(cube,revision='new')
    assert result['state']=='WORLD' and backend.calls==before+1
    assert manager.records[cube['id']]['state']=='WORLD'
