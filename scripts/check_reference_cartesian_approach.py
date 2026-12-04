"""Read-only Cartesian service preview, with request-local target collision object."""
import json,numpy as np,rclpy
from pathlib import Path
from scipy.spatial.transform import Rotation
from moveit_msgs.srv import GetCartesianPath
from geometry_msgs.msg import Pose
# Cartesian service has no planning-scene diff field. Avoid mutating shared scene:
# request path with collision checking against existing scene; separately label that
# target-cube checks must be replayed on the returned path before acceptance.
p=Path('results/gpt_agent_api_review/gpt_6_2_sol/pregrasp_refresh_1795935106');ref=json.load(open(p/'reference_orientation_finger_review.json'));target=np.array(ref['grasp_tcp_matrix']);pre=json.load(open(p/'reference_direction_pregrasp_plan.json'));rclpy.init();n=rclpy.create_node('reference_cartesian_preview');client=n.create_client(GetCartesianPath,'/compute_cartesian_path');assert client.wait_for_service(timeout_sec=5)
req=GetCartesianPath.Request();req.header.frame_id='world';req.group_name='right_arm';req.link_name='openarm_right_hand_tcp';req.start_state.is_diff=True;req.start_state.joint_state.name=pre['joint_names']+['openarm_right_finger_joint1'];req.start_state.joint_state.position=pre['points'][-1]['positions']+[.044];req.max_step=.002;req.jump_threshold=0.;req.avoid_collisions=True
pose=Pose();pose.position.x,pose.position.y,pose.position.z=map(float,target[:3,3]);pose.orientation.x,pose.orientation.y,pose.orientation.z,pose.orientation.w=map(float,Rotation.from_matrix(target[:3,:3]).as_quat());req.waypoints=[pose]
f=client.call_async(req);rclpy.spin_until_future_complete(n,f,timeout_sec=15)
if not f.done() or f.result() is None:raise RuntimeError('Cartesian service timeout')
r=f.result();traj=r.solution.joint_trajectory;out={'hardware_commands':0,'execution_authorized':False,'fraction':r.fraction,'error_code':r.error_code.val,'jump_threshold':0.,'jump_filter_disabled_diagnostic_only':True,'max_step_m':.002,'target_cube_in_service_scene':False,'requires_separate_target_geometry_audit':True,'joint_names':traj.joint_names,'points':[{'positions':list(x.positions),'time_from_start_s':x.time_from_start.sec+x.time_from_start.nanosec/1e9} for x in traj.points]};(p/'reference_cartesian_approach.json').write_text(json.dumps(out,indent=2));print({'fraction':r.fraction,'error_code':r.error_code.val,'points':len(traj.points)});n.destroy_node();rclpy.shutdown()
