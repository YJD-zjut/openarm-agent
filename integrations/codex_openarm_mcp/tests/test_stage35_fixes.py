"""Mock protocol faults + sealed evidence, not hardware success-rate tests."""
import json
from pathlib import Path
import subprocess
import sys
from unittest.mock import patch

import pytest
from openarm_mcp.errors import AdapterError
from openarm_mcp.grasp_preview import GraspPreview,ROOT,SESSION
from openarm_mcp.replay_reader import ReplayReader
from openarm_mcp.snapshot_store import SnapshotStore


@pytest.fixture
def captured():
    store=SnapshotStore();snap,_=ReplayReader(store).call({'case_id':'post_open_observation'})
    g=GraspPreview(store)
    p=g.call('prepare_grasp_preview',dict(snapshot_id=snap['snapshot_id'],camera_name='d415',object_id='red_cube',strategy='top_down',bbox_1000=[500,500,780,800]))
    return g,p,dict(preview_id=p['preview_id'],candidate_id=p['candidates'][0]['candidate_id'])


def fake_response(**fields):
    return {'valid':True,'source':'isolated_moveit','domain_id':73,'namespace':'/openarm_mcp_planning',
            'ready_for_execution':False,'motion_plan_validated':False,'hardware_actions':0,'production_scene_writes':0,**fields}


class Connection:
    def __init__(self,body):self.data=json.dumps(body).encode();self.sock=None;self.sent=None
    def request(self,method,route,body,headers):
        assert method=='POST' and route=='/check'
        self.sent=json.loads(body)
    def getresponse(self):return self
    status=200
    def getheader(self,*args):return 'application/json'
    def read1(self,n):
        part=self.data[:n];self.data=self.data[n:];return part
    def close(self):pass


def test_expired_replay_preview_is_inspectable_but_not_fresh_observation(captured):
    g,p,args=captured;reply=Connection(fake_response(failure_type='fixture_not_a_real_planner'))
    with patch.object(g.store,'clock',return_value=g.store.clock()+31),patch('openarm_mcp.grasp_preview.http.client.HTTPConnection',return_value=reply):
        body=g.call('check_grasp_plan',args)
        assert body['age_exceeds_advisory_window'] and not body['ready_for_execution']
        assert body['evidence_validity']=='immutable_replay_artifact_not_current_robot_state'
        old=g.call('prepare_grasp_preview',dict(snapshot_id=p['snapshot_id'],camera_name='d415',object_id='red_cube',strategy='auto',bbox_1000=[500,500,780,800]))
        assert 'snapshot_expired' not in old['blockers']
        assert old['candidate_generated'] and old['requires_execution_revalidation']
    assert g.store.ttl==30


def test_replay_artifact_must_match_frozen_manifest(captured):
    g,p,args=captured
    g.previews[p['preview_id']][0]['provenance']['observation_source_files']['after_agent_open/d415.jpg']='0'*64
    assert g.call('check_grasp_plan',args)['failure_type']=='replay_source_manifest_mismatch'


def test_open_feedback_is_explicit_not_default_or_live(captured):
    g,p,args=captured;reply=Connection(fake_response(failure_type='fixture'))
    with patch('openarm_mcp.grasp_preview.http.client.HTTPConnection',return_value=reply):
        g.call('check_grasp_plan',args);assert reply.sent['planning_scenario']=='recorded_scene'
        reply=Connection(fake_response(failure_type='fixture'))
    with patch('openarm_mcp.grasp_preview.http.client.HTTPConnection',return_value=reply):
        g.call('check_grasp_plan',{**args,'planning_scenario':'post_open_feedback'})
    assert reply.sent['planning_scenario']=='post_open_feedback'
    assert reply.sent['replay_case_id']=='post_open_observation'


@pytest.mark.parametrize('field,value',[('domain_id',0),('namespace','/move_group'),('source','mock_live'),('ready_for_execution',True)])
def test_wrong_planner_provenance_rejected(captured,field,value):
    g,p,args=captured;reply=Connection(fake_response(**{field:value}))
    with patch('openarm_mcp.grasp_preview.http.client.HTTPConnection',return_value=reply):
        with pytest.raises(AdapterError):g.call('check_grasp_plan',args)


def test_endpoint_or_pregrasp_success_does_not_promote_complete_path(captured):
    g,p,args=captured
    reply=Connection(fake_response(motion_plan_validated=True,segments={'to_pregrasp':{'path_validated':True}}))
    with patch('openarm_mcp.grasp_preview.http.client.HTTPConnection',return_value=reply):
        assert not g.call('check_grasp_plan',args)['motion_plan_validated']
    reply=Connection(fake_response(motion_plan_validated=True,segments={n:{'path_validated':True} for n in ('to_pregrasp','pregrasp_to_grasp','grasp_to_lift')},goals={n:{'ik_error_code':1,'joint_positions':{f'openarm_right_joint{i}':0. for i in range(1,8)}} for n in ('pregrasp','grasp','lift')}))
    with patch('openarm_mcp.grasp_preview.http.client.HTTPConnection',return_value=reply):
        body=g.call('check_grasp_plan',args)
        assert body['motion_plan_validated'] and not body['geometry_validated'] and not body['ready_for_execution']


def test_actual_sealed_opening_result_is_not_command_or_paired_state():
    sys.path.insert(0,str(ROOT/'integrations/codex_openarm_mcp/planning_worker'))
    from gripper_evidence import opening_feedback
    feedback=opening_feedback(SESSION,1796009750165314106)
    assert feedback['position_m']==.0416 and feedback['position_m']!=.044
    assert not feedback['same_frame_measured'] and feedback['rounded_log_value']
    with pytest.raises(ValueError):opening_feedback(SESSION,1)


def test_service_request_serialization_does_not_repeat_attached_add_operations():
    # Uses actual ROS message classes in installed Python3.10, no node creation.
    code='''
import sys
sys.path.insert(0,'integrations/codex_openarm_mcp/planning_worker')
from server import Checker,checker
from moveit_msgs.msg import RobotState,AttachedCollisionObject
assert checker is None
c=object.__new__(Checker);state=RobotState();obj=AttachedCollisionObject();obj.object.id='cube';state.attached_collision_objects=[obj]
a=c.joint_request(state)
assert a.is_diff and not a.attached_collision_objects
assert len(state.attached_collision_objects)==1
from moveit_msgs.msg import PlanningScene
from moveit_msgs.srv import GetMotionPlan
from types import SimpleNamespace
scene=PlanningScene();scene.robot_state=state
c.scene=lambda:scene;c.validity=lambda s:{'valid':True,'contacts':[]}
response=GetMotionPlan.Response();response.motion_plan_response.error_code.val=-6
captured=[]
def call(kind,request):
 assert kind=='plan';captured.append(request);return response
c.call=call
for i in range(1,8):
 state.joint_state.name.append('openarm_right_joint'+str(i));state.joint_state.position.append(0.)
row=c.plan(state,state)
assert not captured[0].motion_plan_request.start_state.is_diff
assert len(captured[0].motion_plan_request.start_state.attached_collision_objects)==1
assert row['failure_type']=='planning_timeout'
'''
    import os
    env=dict(os.environ,ROS_DOMAIN_ID='73',ROS_LOCALHOST_ONLY='1')
    r=subprocess.run(['/usr/bin/python3','-c',code],cwd=ROOT,env=env,capture_output=True,text=True,timeout=15)
    assert r.returncode==0,r.stderr


def test_same_frame_support_comparison_preserves_dimensions_and_xy():
    code='''
import sys,numpy as np
sys.path.insert(0,'.')
from scripts.add_measured_table_scene import box_from_plane
plane={'normal':[-.034624188,-.006823438,.999377109],'offset_d':-.310312878}
b=box_from_plane(plane,length=.4,width=.6,height=.329665,front_x=.1365,center_y=-.00014,margin=0.)
top=np.array(b['center_xyz'])+np.array(b['rotation'])[:,2]*.329665/2
assert np.allclose(top[:2],[.3365,-.00014])
assert abs(top@np.array(b['plane_normal'])+b['plane_offset_d'])<1e-12
assert b['dimensions_xyz']==[.4,.6,.329665] and b['top_margin_m']==0.
'''
    r=subprocess.run(['/usr/bin/python3','-c',code],cwd=ROOT,capture_output=True,text=True,timeout=15)
    assert r.returncode==0,r.stderr


def test_live_compact_artifact_retains_exact_support_pose_and_measured_gripper(captured):
    from copy import deepcopy
    import numpy as np
    g, p, _ = captured
    frame = deepcopy(g.store.get(p['snapshot_id'])['frames']['d415'])
    frame['source'] = 'robot_bridge'
    frame['components']['image']['camera_serial'] = '035622061159'
    frame['robot_evidence'] = {'gripper': {'source':'synthetic_fixture_not_live',
        'revision':frame['revision'], 'positions':[.002],
        'joint_names':['openarm_right_finger_joint1'], 'pairing':'exact_ros_stamp_and_seven_positions'}}
    sid = g.store.put({'d415':frame})
    result = g.call('prepare_grasp_preview', dict(snapshot_id=sid,camera_name='d415',
        object_id='red_cube',strategy='top_down',bbox_1000=[500,500,780,800],
        calibration_mode='historical_reference_diagnostic',support_region_1000=[350,350,950,950],
        support_reason='Fixture replay visually on table; not live test.'))
    assert 'candidates' not in result['geometry_evidence']
    chosen = next(c for c in result['candidates'] if c['pose_estimate_kind']=='support_constrained')
    assert 'key_tcp_poses' not in chosen
    reply = Connection(fake_response(failure_type='mock_no_real_moveit'))
    with patch('openarm_mcp.grasp_preview.http.client.HTTPConnection',return_value=reply):
        checked = g.call('check_grasp_plan',dict(preview_id=result['preview_id'],candidate_id=chosen['candidate_id']))
    assert set(checked['selected_candidate']['key_tcp_poses']) == {'pregrasp','grasp','lift'}
    assert reply.sent['live_context']['gripper']['positions'] == [.002]
    assert reply.sent['planning_scenario'] == 'live_observation'
    surface = result['support_comparison']['support_surface']
    expected_center = np.array(surface['top_center_base_m'])-.025*np.array(surface['normal_base'])
    assert np.allclose(np.array(reply.sent['object_pose_base'])[:3,3],expected_center)
    with patch.object(g.store,'clock',return_value=g.store.clock()+31),patch('openarm_mcp.grasp_preview.http.client.HTTPConnection',return_value=Connection(fake_response(failure_type='mock_no_real_moveit'))):
        expired=g.call('check_grasp_plan',dict(preview_id=result['preview_id'],candidate_id=chosen['candidate_id']))
    assert expired['failure_type']!='snapshot_expired'
    assert expired['age_exceeds_advisory_window'] and expired['requires_execution_revalidation']
    assert not expired['ready_for_execution']
    assert g.store.ttl==30
