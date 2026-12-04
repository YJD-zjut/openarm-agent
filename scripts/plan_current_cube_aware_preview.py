import os
import json,subprocess,os
from pathlib import Path
from scipy.spatial.transform import Rotation
p=Path(os.environ.get('OPENARM_GRASP_PREVIEW_DIR','results/gpt_agent_api_review/gpt_6_2_sol/live_dual_retry_1795932517'));review=p/'reachable_geometry_review';review.mkdir(exist_ok=True);r=json.load(open(p/'current_reachable_contact_candidate.json'));previous=None;summary={}
primary=json.load(open(p/'d415_primary_geometry.json'));ideal=primary['rows'][0]['grasp_candidates'][0]['key_tcp_poses']['grasp'];orientation=Rotation.from_matrix([x[:3] for x in ideal[:3]]).as_quat();box_values=list(r['center_base_m'])+list(orientation)
for name in ['pregrasp','grasp','lift']:
 t=r['key_tcp_poses'][name];rpy=Rotation.from_matrix([x[:3] for x in t[:3]]).as_euler('xyz');outfile=review/f'cube_aware_{name}.json'
 args=['generated/native_moveit_pose_preview/build/native_pose_preview']+[str(t[i][3]) for i in range(3)]+list(map(str,rpy))+[str(outfile),'--ros-args','--params-file','/tmp/openarm-native-planning.yaml'];env=os.environ.copy();env.pop('OPENARM_PREVIEW_START_JOINTS',None);env['OPENARM_PREVIEW_TARGET_BOX']=','.join(map(str,box_values));# Use actual jaw feedback; never silently assume a fully open gripper.
 import rclpy
 from sensor_msgs.msg import JointState
 rclpy.init();node=rclpy.create_node('planning_actual_finger_state');messages=[]
 node.create_subscription(JointState,'/joint_states',messages.append,10)
 import time
 deadline=time.monotonic()+3
 while not messages and time.monotonic()<deadline:rclpy.spin_once(node,timeout_sec=.1)
 if not messages:raise RuntimeError('Actual gripper state missing')
 msg=messages[-1];finger=msg.position[msg.name.index('openarm_right_finger_joint1')]
 if not 0<=time.time_ns()-msg.header.stamp.sec*10**9-msg.header.stamp.nanosec<500000000:raise RuntimeError('Actual gripper state stale')
 env['OPENARM_PREVIEW_FINGER_POSITION']=str(finger)
 node.destroy_node();rclpy.shutdown()
 if previous is not None:env['OPENARM_PREVIEW_START_JOINTS']=','.join(map(str,previous))
 with (review/f'cube_aware_{name}.log').open('w') as f:ret=subprocess.run(args,stdout=f,stderr=subprocess.STDOUT,timeout=45,env=env)
 summary[name]={'process_returncode':ret.returncode,'start':'fresh MoveIt monitored state' if previous is None else 'preceding planned endpoint','execution_authorized':False};print(name,ret.returncode,flush=True)
 if ret.returncode:break
 plan=json.load(open(outfile));previous=plan['points'][-1]['positions'];summary[name].update(duration_s=plan['points'][-1]['time_from_start_s'],point_count=len(plan['points']))
(review/'cube_aware_planning_summary.json').write_text(json.dumps(summary,indent=2))
