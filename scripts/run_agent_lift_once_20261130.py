"""User-requested one 30mm lift, existing frozen 6D loop and collision checks."""
import argparse,copy,json,sys,time
from pathlib import Path
from types import SimpleNamespace
import numpy as np,yaml
from scipy.spatial.transform import Rotation
ROOT=Path(__file__).resolve().parents[1];sys.path[:0]=[str(ROOT/'src'),str(ROOT/'scripts')]
from execute_moveit_then_pose6d import HardwareHooks,read,save
from controllers.serial_chain_kinematics import SerialChainKinematics
from planning.compensation_aware_reference import bounded_reference
from run_right_pose6d_steps import capture

def main():
 ap=argparse.ArgumentParser();ap.add_argument('--output',type=Path,required=True);ap.add_argument('--execute',action='store_true');ap.add_argument('--approved-initial-object-table-contact',action='store_true');a=ap.parse_args();out=a.output.resolve();out.mkdir(exist_ok=False)
 session=ROOT/'results/agent_restart_20261130_1796009473715929446'
 args=SimpleNamespace(output=out,bridge='http://127.0.0.1:18765',motion_seconds=24,position_tolerance_mm=3.,orientation_tolerance_deg=1.,config=ROOT/'config/moveit_pose6d_frozen.yaml',binary=ROOT/'generated/pose6d_runtime/build/cartesian_outer_loop',check_live_corridor=True)
 h=HardwareHooks(args,np.eye(4));h.model=SerialChainKinematics.from_urdf_file(ROOT/'generated/v10_bimanual_stock_gravity.urdf','right')
 retained=read(ROOT/'generated/j4_terminal_test/last_cartesian_state.json')['wire_q'];actual,wire=capture(out/'anchor_receiver',retained);wire=np.array(wire)
 initial=h.model.forward(actual);goal=initial.copy();goal[2,3]+=.03;h.goal=goal;h.retained=wire.tolist();h.snapshot('before_lift')
 reference,ik=bounded_reference(h.model,actual,wire,goal,motion_seconds=24);seed=wire-actual
 np.savetxt(out/'reference.csv',reference,delimiter=',',header='time_s,q1,q2,q3,q4,q5,q6,q7',comments='');save(out/'reference_evidence.json',ik)
 cfg=yaml.safe_load(args.config.read_text());params=cfg['cartesian_position_outer_loop']['ros__parameters'];params.update(execute=False,reference_csv=str(out/'reference.csv'),log=str(out/'motion.csv'),expected_initial_actual=actual.tolist(),expected_retained_reference=wire.tolist(),initial_correction_rad=seed.tolist(),initial_filtered_velocity_rad_s=[0.]*7);(out/'bound.yaml').write_text(yaml.safe_dump(cfg));h.duration=float(reference[-1,0])
 # Attached cube is request-local; the stale world copy is removed explicitly below.
 import rclpy
 from moveit_msgs.srv import GetStateValidity,ApplyPlanningScene,GetPlanningScene
 from moveit_msgs.msg import PlanningSceneComponents
 from moveit_msgs.msg import PlanningScene
 from moveit_msgs.msg import AttachedCollisionObject,CollisionObject
 from shape_msgs.msg import SolidPrimitive
 from geometry_msgs.msg import Pose
 from sensor_msgs.msg import JointState
 rclpy.init();n=rclpy.create_node('agent_attached_lift_check');states=[];n.create_subscription(JointState,'/joint_states',states.append,10);client=n.create_client(GetStateValidity,'/check_state_validity')
 report={'passed':False,'checked':0,'motion_commands':0,'live_scene_modified':False,'attachment_assumption':'same stationary nominal 50mm cube held rigidly; retention untested'}
 try:
  if not client.wait_for_service(timeout_sec=4):raise RuntimeError('collision_service_missing')
  until=time.monotonic()+3
  while not states and time.monotonic()<until:rclpy.spin_once(n,timeout_sec=.05)
  if not states:raise RuntimeError('collision_check_state_missing')
  surface=read(session/'final_target_recovery/automatic_geometry.json')['surface'];up=np.array(surface['normal_base']);x=np.array(surface['major_axis_base']);x/=np.linalg.norm(x);y=np.cross(up,x);y/=np.linalg.norm(y);x=np.cross(y,up)
  cube=np.eye(4);cube[:3,:3]=np.c_[x,y,up];cube[:3,3]=np.array(surface['top_center_base_m'])-.025*up;local=np.linalg.inv(initial)@cube;quat=Rotation.from_matrix(local[:3,:3]).as_quat()
  attached=AttachedCollisionObject();attached.link_name='openarm_right_hand_tcp';attached.touch_links=['openarm_right_hand','openarm_right_hand_tcp','openarm_right_right_finger','openarm_right_left_finger'];attached.object.header.frame_id=attached.link_name;attached.object.id='lifted_red_block';attached.object.operation=CollisionObject.ADD;attached.object.primitives=[SolidPrimitive(type=SolidPrimitive.BOX,dimensions=[.05,.05,.05])]
  pose=Pose();pose.position.x,pose.position.y,pose.position.z=map(float,local[:3,3]);pose.orientation.x,pose.orientation.y,pose.orientation.z,pose.orientation.w=map(float,quat);attached.object.primitive_poses=[pose]
  # Normal grasp lifecycle: remove the world copy before testing an attached copy.
  ac=n.create_client(ApplyPlanningScene,'/apply_planning_scene')
  if not ac.wait_for_service(timeout_sec=4):raise RuntimeError('scene_service_missing')
  gc=n.create_client(GetPlanningScene,'/get_planning_scene');gc.wait_for_service(timeout_sec=4)
  gr=GetPlanningScene.Request();gr.components.components=PlanningSceneComponents.WORLD_OBJECT_NAMES
  gf=gc.call_async(gr);rclpy.spin_until_future_complete(n,gf,timeout_sec=4)
  if not gf.done() or gf.result() is None:raise RuntimeError('scene_readback_missing')
  if 'current_target_red_cube' in [o.id for o in gf.result().scene.world.collision_objects]:
   update=ApplyPlanningScene.Request();update.scene.is_diff=True;removed=CollisionObject();removed.id='current_target_red_cube';removed.operation=CollisionObject.REMOVE;update.scene.world.collision_objects=[removed]
   uf=ac.call_async(update);rclpy.spin_until_future_complete(n,uf,timeout_sec=4)
   if not uf.done() or uf.result() is None or not uf.result().success:raise RuntimeError('world_to_attached_scene_update_failed')
  report['live_scene_modified']=True;report['removed_world_duplicate']='current_target_red_cube';report['table_contact_samples']=[]
  vectors=np.unique(np.round(np.r_[reference[:,1:],reference[:,1:]+seed],10),axis=0)
  for q in vectors:
   req=GetStateValidity.Request();req.group_name='right_arm';req.robot_state.joint_state=copy.deepcopy(states[-1]);req.robot_state.is_diff=True;req.robot_state.attached_collision_objects=[attached]
   positions=list(req.robot_state.joint_state.position)
   for j,v in enumerate(q):positions[list(req.robot_state.joint_state.name).index(f'openarm_right_joint{j+1}')]=float(v)
   req.robot_state.joint_state.position=positions;f=client.call_async(req);rclpy.spin_until_future_complete(n,f,timeout_sec=3)
   if not f.done() or f.result() is None:raise RuntimeError('collision_check_timeout')
   report['checked']+=1
   if not f.result().valid:
    contacts=[(c.contact_body_1,c.contact_body_2) for c in f.result().contacts]
    if all(set(pair)=={'front_table','lifted_red_block'} for pair in contacts) and contacts:
     report['table_contact_samples'].append(report['checked'])
    else:
     report['contacts']=contacts;raise RuntimeError('attached_lift_path_collision')
  report['other_collision_checks_passed']=True
  report['user_approved_initial_object_table_contact']=a.approved_initial_object_table_contact
  report['approved_contact_pair']=['front_table','lifted_red_block'] if a.approved_initial_object_table_contact else None
  report['passed']=not report['table_contact_samples'] or a.approved_initial_object_table_contact
 finally:save(out/'runtime_correction_corridor.json',report);n.destroy_node();rclpy.shutdown()
 save(out/'review.json',{'user_authorized':True,'delta_base_m':[0,0,.03],'initial_tcp':initial.tolist(),'goal':goal.tolist(),'frozen_parameters':True,'gripper_commands':0,'new_thresholds':False})
 print(json.dumps({k:v for k,v in report.items() if k!='table_contact_samples'}),flush=True)
 if not report['passed']:print('INITIAL OBJECT-TABLE MODEL CONTACT REQUIRES USER REVIEW; NO MOTION');return
 print('ATTACHED LIFT PATH PREPARED',flush=True)
 if not a.execute:return
 with (out/'execution_claim.json').open('x') as f:json.dump({'user_instruction':'continue lifting','unix_ns':time.time_ns(),'one_lift_only':True,'user_approved_initial_object_table_contact':a.approved_initial_object_table_contact},f)
 result={'success':False,'motion_started':False,'gripper_commands':0,'automatic_retry':False}
 try:
  # Existing passive anchor binds exact retained wire codes immediately before lift.
  capture(out/'execution_anchor',wire);result['motion_started']=True;result['correction']=h.correct()
  if not result['correction']['completed'] or result['correction']['guard_fault'] is not None:raise RuntimeError('lift_incomplete_or_guard_fault')
  obs=h.observe();result['assessment']=h.assess(goal,obs);result['success']=result['assessment']['arrived']
 except Exception as error:result['error']=str(error)
 finally:save(out/'lift_result.json',result);print(json.dumps(result,indent=2))
if __name__=='__main__':main()
