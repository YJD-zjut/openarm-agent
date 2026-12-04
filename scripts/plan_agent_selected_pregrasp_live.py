"""Current Agent candidate -> same-ID scene update, measured-finger IK and plan.
No arm/gripper execution. Uses baseline MoveIt planning and path-review approach.
"""
import argparse,copy,hashlib,json,sys,time
from pathlib import Path
import numpy as np
ROOT=Path(__file__).resolve().parents[1];sys.path[:0]=[str(ROOT/'src'),str(ROOT/'scripts')]
from scene.manager import SceneManager,pose
from scene.ros_backend import MoveItSceneBackend
from controllers.serial_chain_kinematics import SerialChainKinematics
from run_right_pose6d_steps import capture


def main():
 import rclpy
 from rclpy.action import ActionClient
 from sensor_msgs.msg import JointState
 from moveit_msgs.action import MoveGroup
 from moveit_msgs.srv import GetPositionIK,GetStateValidity
 from moveit_msgs.msg import Constraints,JointConstraint
 from rosidl_runtime_py.set_message import set_message_fields
 ap=argparse.ArgumentParser();ap.add_argument('session',type=Path);ap.add_argument('--output-name',default='approach_preparation');ap.add_argument('--matched-candidate',type=Path);ap.add_argument('--branch-screen',type=Path);a=ap.parse_args();out=a.session/a.output_name;out.mkdir(exist_ok=False)
 decision=json.loads((a.session/'decision.json').read_text())['answer'];assert decision['next_skill'] in ('approach','prepare_grasp')
 if a.branch_screen:
  branch=json.loads(a.branch_screen.read_text());decision=copy.deepcopy(decision);decision['candidate_index']=branch['selected']['candidate_index']
 elif a.matched_candidate:
  match=json.loads(a.matched_candidate.read_text());decision=copy.deepcopy(decision);decision['candidate_index']=match['candidate_index']
 else:
  assert decision['next_skill']=='approach'
 geo=json.loads((a.session/'geometry_preview.json').read_text());candidate=geo['candidates'][decision['candidate_index']];assert candidate['strategy']=='top_down'
 goal=np.array(candidate['key_tcp_poses']['pregrasp']);(out/'goal.json').write_text(json.dumps({'key_tcp_poses':{'pregrasp':goal.tolist()},'source_revision':geo['revision']},indent=2))
 expected=json.loads((ROOT/'results/pick_place_startup_hold_1796028873743318362/current_start.json').read_text())['wire_q'];actual,wire=capture(out/'anchor_receiver',expected)
 rclpy.init();n=rclpy.create_node('agent_selected_pregrasp_plan');states=[];n.create_subscription(JointState,'/joint_states',states.append,10)
 report={'motion_commands':0,'new_execution_thresholds':False,'new_collision_exemptions':False,'candidate_index':decision['candidate_index'],'target_revision':geo['revision']}
 def wait(f,timeout=5):
  rclpy.spin_until_future_complete(n,f,timeout_sec=timeout)
  if not f.done() or f.result() is None:raise RuntimeError('planning_response_missing')
  return f.result()
 def call(c,req):
  if not c.wait_for_service(timeout_sec=4):raise RuntimeError('planning_service_missing')
  return wait(c.call_async(req))
 try:
  backend=MoveItSceneBackend(n,timeout_sec=4);manifest=json.loads((ROOT/'config/scene/measured_20261130.json').read_text());m=SceneManager(backend,ROOT/'results/agent_pick_place_live_20261130_01/grasp_preparation/scene_state.json',manifest['protected'],aliases={'lifted_red_block':'current_target_red_cube'})
  obj=copy.deepcopy(m.records['current_target_red_cube']['object']);surface=geo['surface'];z=np.array(surface['normal_base']);z/=np.linalg.norm(z);x=np.array(surface['major_axis_base']);x-=z*(x@z);x/=np.linalg.norm(x);t=np.eye(4);t[:3,:3]=np.c_[x,np.cross(z,x),z];t[:3,3]=np.array(surface['top_center_base_m'])-.025*z;obj['pose']=pose(t);report['world_update']=m.update_world(obj,revision=geo['revision'])
  end=time.monotonic()+3
  while not states and time.monotonic()<end:rclpy.spin_once(n,timeout_sec=.05)
  if not states:raise RuntimeError('actual_joint_state_missing')
  state=copy.deepcopy(states[-1]);names=[f'openarm_right_joint{i}' for i in range(1,8)];report['actual_fingers']={k:v for k,v in zip(state.name,state.position) if 'right_finger' in k}
  ikreq=GetPositionIK.Request();k=ikreq.ik_request;k.group_name='right_arm';k.ik_link_name='openarm_right_hand_tcp';k.avoid_collisions=True;k.timeout.sec=1;k.robot_state.is_diff=True;k.robot_state.joint_state=state;k.pose_stamped.header.frame_id='world';set_message_fields(k.pose_stamped.pose,pose(goal));ik=call(n.create_client(GetPositionIK,'/compute_ik'),ikreq);report['measured_finger_ik_code']=ik.error_code.val
  if ik.error_code.val!=1:raise RuntimeError('measured_finger_pregrasp_ik_failed')
  target=[ik.solution.joint_state.position[list(ik.solution.joint_state.name).index(name)] for name in names]
  if a.branch_screen:
   if branch['source_revision']!=geo['revision']:raise ValueError('branch_geometry_revision_mismatch')
   target=branch['selected']['q'];report['branch_source']=str(a.branch_screen);report['minimum_joint_margin_rad']=branch['selected']['minimum_joint_margin_rad']
  g=MoveGroup.Goal();g.planning_options.plan_only=True;req=g.request;req.group_name='right_arm';req.start_state.is_diff=True;req.start_state.joint_state=copy.deepcopy(state)
  positions=list(state.position)
  for name,q in zip(names,wire):positions[list(state.name).index(name)]=float(q)
  req.start_state.joint_state.position=positions;req.allowed_planning_time=10.;req.num_planning_attempts=10;req.max_velocity_scaling_factor=.15;req.max_acceleration_scaling_factor=.1
  c=Constraints()
  # Numerical joint-goal accuracy, not a changed live execution threshold.
  for name,q in zip(names,target):c.joint_constraints.append(JointConstraint(joint_name=name,position=q,tolerance_above=.00001,tolerance_below=.00001,weight=1.))
  req.goal_constraints=[c];client=ActionClient(n,MoveGroup,'/move_action')
  if not client.wait_for_server(timeout_sec=4):raise RuntimeError('moveit_missing')
  handle=wait(client.send_goal_async(g));
  if not handle.accepted:raise RuntimeError('planning_rejected')
  r=wait(handle.get_result_async(),25).result;jt=r.planned_trajectory.joint_trajectory;report['moveit_error_code']=r.error_code.val
  if r.error_code.val!=1:raise RuntimeError('pregrasp_planning_failed')
  plan={'planning_only':True,'error_code':1,'joint_names':list(jt.joint_names),'points':[{'positions':list(x.positions),'velocities':list(x.velocities),'accelerations':list(x.accelerations),'time_from_start_s':x.time_from_start.sec+x.time_from_start.nanosec*1e-9} for x in jt.points],'command_continuity':{'actual_start':actual.tolist(),'retained_wire':list(wire)},'target_revision':geo['revision'],'agent_decision':str(a.session/'decision.json'),'motion_commands':0}
  (out/'plan.json').write_text(json.dumps(plan,indent=2))
  probe=n.create_client(GetStateValidity,'/check_state_validity');checked=0;bad=[]
  for aa,bb in zip(plan['points'][:-1],plan['points'][1:]):
   aa=np.array(aa['positions']);bb=np.array(bb['positions']);count=max(1,int(np.ceil(np.max(abs(bb-aa))/.01)))
   for u in np.linspace(0,1,count+1):
    vals=aa+(bb-aa)*u;vr=GetStateValidity.Request();vr.group_name='right_arm';vr.robot_state.is_diff=True;vr.robot_state.joint_state=copy.deepcopy(state);pos=list(state.position)
    for name,q in zip(jt.joint_names,vals):pos[list(state.name).index(name)]=float(q)
    vr.robot_state.joint_state.position=pos;v=call(probe,vr);checked+=1
    if not v.valid:bad.append([[cc.contact_body_1,cc.contact_body_2] for cc in v.contacts])
  model=SerialChainKinematics.from_urdf_file(ROOT/'generated/v10_bimanual_stock_gravity.urdf','right');endpoint=model.forward(plan['points'][-1]['positions']);from scipy.spatial.transform import Rotation
  report.update(checked_states=checked,invalid_contacts=bad,endpoint_position_error_m=float(np.linalg.norm(endpoint[:3,3]-goal[:3,3])),endpoint_orientation_error_rad=float(Rotation.from_matrix(endpoint[:3,:3].T@goal[:3,:3]).magnitude()),duration_s=plan['points'][-1]['time_from_start_s'],passed=not bad)
  report['correction_corridor_status']='existing executor checks actual-bound corridor after JTC before 6D motion; not yet performed'
 except Exception as e:report.update(passed=False,error=str(e))
 finally:(out/'report.json').write_text(json.dumps(report,indent=2));n.destroy_node();rclpy.shutdown()
 print(json.dumps({k:v for k,v in report.items() if k!='world_update'}))
if __name__=='__main__':main()
