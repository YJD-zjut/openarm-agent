"""Agent-selected target -> geometry, acknowledged scene update and IK screening.
No motion, gripper actions, collision exemption or execution permission.
"""
import argparse,copy,json,sys,time,base64
from pathlib import Path
import cv2,numpy as np,yaml
ROOT=Path(__file__).resolve().parents[1];sys.path[:0]=[str(ROOT/'src')]
from planning.object_grasp import preview_object_grasp
from scene.manager import SceneManager,pose
from scene.ros_backend import MoveItSceneBackend,ros_fields


def main():
 import rclpy
 from sensor_msgs.msg import JointState
 from moveit_msgs.srv import GetPositionIK,GetStateValidity
 from rosidl_runtime_py.set_message import set_message_fields
 p=argparse.ArgumentParser();p.add_argument('session',type=Path);a=p.parse_args();out=a.session/'grasp_preparation';out.mkdir(exist_ok=False)
 decision=json.loads((a.session/'decision.json').read_text())['answer'];assert decision['next_skill']=='prepare_grasp'
 evidence=json.loads((a.session/'evidence.json').read_text());obs=evidence['observations']['d415'];raw=json.loads((a.session/'d415.json').read_text());im=cv2.imread(str(a.session/'d415.jpg'));depth=np.load(a.session/'d415_depth.npy');cfg=yaml.safe_load((ROOT/'config/object_grasp_preview.yaml').read_text())
 selection={'target_id':decision['target_id'],'bbox_1000':decision['bbox_1000'],'shape_hint':'box','grasp_mode':decision['grasp_strategy']}
 preview=preview_object_grasp(im,depth,raw['rgbd'],selection,cfg,revision=raw['revision'],camera_to_base=obs['T_base_camera'],current_tcp=obs['T_base_tcp'],geometry_verified=False)
 (out/'geometry.json').write_text(json.dumps(preview,indent=2))
 if preview['status']!='preview':raise RuntimeError('selected_target_geometry_failed:'+str(preview.get('reason')))
 surface=preview['surface'];z=np.array(surface['normal_base']);z/=np.linalg.norm(z);x=np.array(surface['major_axis_base']);x-=z*(z@x);x/=np.linalg.norm(x);y=np.cross(z,x)
 obj=np.eye(4);obj[:3,:3]=np.c_[x,y,z];obj[:3,3]=np.array(surface['top_center_base_m'])-.025*z
 template=json.loads((ROOT/'logs/agent_lift_20261130_01/scene_readback.json').read_text());cube=next(o for o in template['world']['collision_objects'] if o['id']=='current_target_red_cube');cube['operation']=0;cube['pose']=pose(obj)
 rclpy.init();node=rclpy.create_node('agent_selected_target_prepare');states=[];node.create_subscription(JointState,'/joint_states',states.append,10)
 report={'motion_commands':0,'new_thresholds':False,'new_collision_exemptions':False,'strategy':decision['grasp_strategy'],'opening_sweep':[],'candidates':[]}
 def call(c,req):
  if not c.wait_for_service(timeout_sec=4):raise RuntimeError('planning_service_missing')
  f=c.call_async(req);rclpy.spin_until_future_complete(node,f,timeout_sec=5)
  if not f.done() or f.result() is None:raise RuntimeError('planning_service_response_missing')
  return f.result()
 try:
  backend=MoveItSceneBackend(node,timeout_sec=4);manifest=json.loads((ROOT/'config/scene/measured_20261130.json').read_text());manager=SceneManager(backend,out/'scene_state.json',manifest['protected'],aliases={'lifted_red_block':'current_target_red_cube'})
  report['world_update']=manager.update_world(cube,revision=raw['revision']);(out/'scene_readback.json').write_text(json.dumps(backend.read(),indent=2))
  end=time.monotonic()+3
  while not states and time.monotonic()<end:rclpy.spin_once(node,timeout_sec=.05)
  if not states:raise RuntimeError('joint_state_missing')
  state=copy.deepcopy(states[-1]);finger_names=[n for n in state.name if n.startswith('openarm_right_finger_joint')];report['measured_fingers']={n:state.position[list(state.name).index(n)] for n in finger_names}
  # 33-state model preview of the same full-open hypothesis used in the baseline.
  validclient=node.create_client(GetStateValidity,'/check_state_validity')
  for u in np.linspace(0,1,33):
   req=GetStateValidity.Request();req.group_name='right_arm';req.robot_state.is_diff=True;req.robot_state.joint_state=copy.deepcopy(state);pos=list(state.position)
   for n in finger_names:
    j=list(state.name).index(n);pos[j]=(1-u)*state.position[j]+u*.044
   req.robot_state.joint_state.position=pos;r=call(validclient,req);report['opening_sweep'].append({'fraction':float(u),'valid':r.valid,'contacts':[[c.contact_body_1,c.contact_body_2] for c in r.contacts]})
  ik=node.create_client(GetPositionIK,'/compute_ik')
  for index,candidate in enumerate(preview['candidates']):
   row={'candidate_index':index,'strategy':candidate['strategy'],'tilt_deg':candidate['approach_tilt_deg'],'phases':[],'planning_finger_slide_m':.044,'opening_is_hypothesis_not_measurement':True}
   start=copy.deepcopy(state);pos=list(start.position)
   for n in finger_names:pos[list(start.name).index(n)]=.044
   start.position=pos
   for phase in ['pregrasp','grasp']:
    req=GetPositionIK.Request();k=req.ik_request;k.group_name='right_arm';k.ik_link_name='openarm_right_hand_tcp';k.avoid_collisions=True;k.timeout.sec=1;k.robot_state.is_diff=True;k.robot_state.joint_state=start;k.pose_stamped.header.frame_id='world';set_message_fields(k.pose_stamped.pose,pose(candidate['key_tcp_poses'][phase]));r=call(ik,req);entry={'phase':phase,'error_code':r.error_code.val}
    if r.error_code.val==1:entry.update(joint_names=list(r.solution.joint_state.name),positions=list(r.solution.joint_state.position));start=r.solution.joint_state
    row['phases'].append(entry)
    if r.error_code.val!=1:break
   row['passed']=len(row['phases'])==2 and all(e['error_code']==1 for e in row['phases']);report['candidates'].append(row)
  report['opening_sweep_valid']=all(r['valid'] for r in report['opening_sweep']);report['feasible_candidates']=sum(r['passed'] for r in report['candidates'])
 except Exception as e:report['error']=str(e)
 finally:
  (out/'report.json').write_text(json.dumps(report,indent=2));node.destroy_node();rclpy.shutdown()
 print(json.dumps({k:v for k,v in report.items() if k not in ['world_update','opening_sweep','candidates']}));print([(r['candidate_index'],r['passed'],[(x['phase'],x['error_code']) for x in r['phases']]) for r in report['candidates']])
if __name__=='__main__':main()
