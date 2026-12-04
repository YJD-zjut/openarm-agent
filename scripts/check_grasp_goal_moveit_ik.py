import sys,json
from pathlib import Path
sys.path.insert(0,'scripts')
import rclpy
from check_moveit_state_validity import StateValidityProbe
from moveit_msgs.srv import GetPositionIK
from geometry_msgs.msg import PoseStamped
from scipy.spatial.transform import Rotation
p=Path('results/gpt_agent_api_review/gpt_6_2_sol/completion_depth_1795929130/original_handeye_recomputed')
data=json.loads((p/'hard_bounds_multistart_ik.json').read_text())
rclpy.init();n=StateValidityProbe('right');n.wait_for_current();assert n.client.wait_for_service(timeout_sec=4)
report={'hardware_commands':0,'left_state_note':'Only supplied joint state is measured; absent left state remains planning scene default, not independently verified','goals':{}}
client=n.create_client(GetPositionIK,'/compute_ik');assert client.wait_for_service(timeout_sec=4)
data['goals']['adjusted_orientation']={'target':data['same_position_adjusted_orientation_candidates'][0]['T_base_tcp'],'solutions':[data['same_position_adjusted_orientation_candidates'][0]]}
for name in ['pregrasp','grasp','adjusted_orientation']:
 d=data['goals'][name];q=d['solutions'][0]['q_rad'];v=n.check(q)
 out={'nearest_solution_state_valid':v.valid,'contacts':[{'body1':x.contact_body_1,'body2':x.contact_body_2,'depth_m':x.depth} for x in v.contacts],'ik':[]}
 for avoid in [False,True]:
  req=GetPositionIK.Request();ik=req.ik_request;ik.group_name='right_arm';ik.ik_link_name='openarm_right_hand_tcp';ik.avoid_collisions=avoid;ik.timeout.sec=2
  ik.robot_state.joint_state.name=n.joint_names;ik.robot_state.joint_state.position=q;ik.robot_state.is_diff=True
  ik.pose_stamped.header.frame_id='world';t=d['target'];pose=ik.pose_stamped.pose
  pose.position.x=t[0][3];pose.position.y=t[1][3];pose.position.z=t[2][3]
  quat=Rotation.from_matrix([row[:3] for row in t[:3]]).as_quat();pose.orientation.x,pose.orientation.y,pose.orientation.z,pose.orientation.w=map(float,quat)
  future=client.call_async(req);rclpy.spin_until_future_complete(n,future,timeout_sec=6)
  r=future.result() if future.done() else None;out['ik'].append({'avoid_collisions':avoid,'error_code':r.error_code.val if r else None})
 report['goals'][name]=out
(p/'moveit_goal_ik_validity.json').write_text(json.dumps(report,indent=2));print(json.dumps(report,indent=2));n.destroy_node();rclpy.shutdown()
