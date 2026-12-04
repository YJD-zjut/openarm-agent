"""Read-only dense state checks of saved planning trajectories. Never executes."""
import json,sys
from pathlib import Path
import numpy as np
from scipy.spatial.transform import Rotation
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'src'))
from scene.ros_backend import MoveItSceneBackend,ros_fields
from controllers.serial_chain_kinematics import SerialChainKinematics


def main():
 import rclpy
 from moveit_msgs.srv import GetStateValidity
 from rosidl_runtime_py.set_message import set_message_fields
 p=ROOT/'results/pick_place_development_20261130/wide_region_fixture';data=json.loads((p/'reachable_place_replay.json').read_text())
 model=SerialChainKinematics.from_urdf_file(ROOT/'generated/v10_bimanual_stock_gravity.urdf','right')
 rclpy.init();node=rclpy.create_node('place_plan_verification_only');backend=MoveItSceneBackend(node,timeout_sec=4)
 c=node.create_client(GetStateValidity,'/check_state_validity');report={'hardware_commands':0,'scene_mutations':0,'plans':{}}
 try:
  before=backend.read()
  if not c.wait_for_service(timeout_sec=4):raise RuntimeError('state_validity_service_missing')
  for filename in ['preplace_moveit_plan.json','place_moveit_plan.json']:
   plan=json.loads((p/filename).read_text());traj=plan['trajectory']['joint_trajectory'];rows=[]
   # Saved waypoints plus 9 evenly spaced states inside every planned interval.
   q=np.array([v['positions'] for v in traj['points']]);samples=[q[0]]
   for a,b in zip(q,q[1:]):samples.extend(a+(b-a)*u for u in np.linspace(.1,1,10))
   for v in samples:
    start=json.loads(json.dumps(plan['joint_state']))
    for name,value in zip(traj['joint_names'],v):start['position'][start['name'].index(name)]=float(value)
    req=GetStateValidity.Request();req.group_name='right_arm'
    set_message_fields(req.robot_state,ros_fields({'is_diff':True,'joint_state':start,'attached_collision_objects':[data['request_local_attachment']]}))
    f=c.call_async(req);rclpy.spin_until_future_complete(node,f,timeout_sec=4)
    if not f.done() or f.result() is None:raise RuntimeError('collision_check_missing')
    result=f.result();rows.append({'valid':result.valid,'contacts':[[x.contact_body_1,x.contact_body_2] for x in result.contacts]})
   target=np.array(data[plan['goal_key']]);end=model.forward(q[-1]);delta=end[:3,:3].T@target[:3,:3]
   report['plans'][filename]={'checked_states':len(rows),'all_valid':all(r['valid'] for r in rows),'invalid_states':[r for r in rows if not r['valid']],
      'endpoint_position_error_m':float(np.linalg.norm(end[:3,3]-target[:3,3])),
      'endpoint_orientation_error_rad':float(np.linalg.norm(Rotation.from_matrix(delta).as_rotvec()))}
  after=backend.read()
  report['world_geometry_unchanged']=before['world']==after['world']
  report['attached_geometry_unchanged']=before['robot_state']['attached_collision_objects']==after['robot_state']['attached_collision_objects']
  report['passed']=all(v['all_valid'] for v in report['plans'].values()) and report['world_geometry_unchanged'] and report['attached_geometry_unchanged']
  (p/'plan_verification.json').write_text(json.dumps(report,indent=2));print(json.dumps(report))
 finally:node.destroy_node();rclpy.shutdown()
if __name__=='__main__':main()
