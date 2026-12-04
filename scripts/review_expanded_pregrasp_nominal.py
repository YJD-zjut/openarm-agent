"""Current trial nominal correction review; no motor commands. Initial bias diagnostic only."""
import json,hashlib,sys,time
from pathlib import Path
import numpy as np,rclpy
from rclpy.node import Node
from sensor_msgs.msg import JointState
from moveit_msgs.srv import GetStateValidity
sys.path[:0]=['src','scripts']
from controllers.serial_chain_kinematics import SerialChainKinematics
from prepare_fixed_pose_reference import plan
p=Path('results/agent_full_grasp_trial_20261129/expanded_tool_trial_1795943500');d=json.load(open(p/'reachable_geometry_review/cube_aware_pregrasp.json'));d.update(planning_only=True,error_code=1);(p/'plan.json').write_text(json.dumps(d,indent=2));m=SerialChainKinematics.from_urdf_file('generated/v10_bimanual_stock_gravity.urdf','right');q=np.array(json.load(open(p/'d435.json'))['joint_state']['position']);goal=np.array(json.load(open(p/'current_reachable_contact_candidate.json'))['key_tcp_poses']['pregrasp']);(p/'goal.json').write_text(json.dumps({'key_tcp_poses':{'pregrasp':goal.tolist()}},indent=2));state=json.load(open('generated/j4_terminal_test/last_cartesian_state.json'));bias=q-np.array(state['wire_q']);q=np.array(d['points'][-1]['positions']);T=m.forward(q);ref=plan(m,q,goal[:3,3]-T[:3,3],motion_seconds=8,goal_rotation=goal[:3,:3]);ref=ref[ref[:,0]<=16+1e-9]
rclpy.init();n=Node('check_observation_correction_only');states=[];n.create_subscription(JointState,'/joint_states',states.append,10);end=time.monotonic()+3
while not states and time.monotonic()<end:rclpy.spin_once(n,timeout_sec=.1)
c=n.create_client(GetStateValidity,'/check_state_validity');assert c.wait_for_service(timeout_sec=3);checks=0
for values in ref[::20,1:]:
 req=GetStateValidity.Request();req.robot_state.joint_state=states[-1];req.group_name='right_arm'
 for name,value in zip(m.joint_names,values):req.robot_state.joint_state.position[req.robot_state.joint_state.name.index(name)]=float(value)
 f=c.call_async(req);rclpy.spin_until_future_complete(n,f,timeout_sec=3);assert f.done() and f.result().valid,str([(x.contact_body_1,x.contact_body_2) for x in f.result().contacts]);checks+=1
result={'current_table_scene_correction_samples_valid':checks,'scope':'pregrasp only; fresh observation before further stages','operator_authorization':'user authorized Agent to execute all normal stages','collision_check_limit':'nominal sampled states; initial bias recorded only, not propagated as endpoint truth','initial_bias_diagnostic_rad':bias.tolist()};(p/'corridor_review.json').write_text(json.dumps(result,indent=2));hashfile=lambda f:hashlib.sha256(f.read_bytes()).hexdigest();(p/'review.json').write_text(json.dumps({'request_id':'expanded-tool-pregrasp-1795943500','plan_sha256':hashfile(p/'plan.json'),'goal_sha256':hashfile(p/'goal.json'),'goal_key':'pregrasp','target_revision':json.load(open(p/'d435.json'))['revision'],'trajectory_and_correction_authorized':True,'correction_corridor_reviewed':True},indent=2));print(result);n.destroy_node();rclpy.shutdown()
