"""Offline bounded IK and request-local MoveIt state validity; no motion API."""
import json,sys
from pathlib import Path
import numpy as np
from scipy.optimize import least_squares
from scipy.spatial.transform import Rotation
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'src'))
from controllers.serial_chain_kinematics import SerialChainKinematics
from scene.ros_backend import ros_fields


def main():
 import rclpy
 from moveit_msgs.srv import GetStateValidity
 from moveit_msgs.msg import AttachedCollisionObject
 from rosidl_runtime_py.set_message import set_message_fields
 from sensor_msgs.msg import JointState
 p=ROOT/'results/pick_place_development_20261130';data=json.loads((p/'place_replay.json').read_text())
 model=SerialChainKinematics.from_urdf_file(ROOT/'generated/v10_bimanual_stock_gravity.urdf','right')
 initial=np.array(json.loads((p/'latest_d435.json').read_text())['joint_state']['position'])
 rng=np.random.default_rng(3011);seeds=[initial,*rng.uniform(model.lower_bounds,model.upper_bounds,(15,7))]
 report={'hardware_commands':0,'live_scene_mutations':0,'goals':{}}
 rclpy.init();n=rclpy.create_node('place_ik_readonly_diagnostic');client=n.create_client(GetStateValidity,'/check_state_validity')
 try:
  if not client.wait_for_service(timeout_sec=4):raise RuntimeError('validity_service_missing')
  for key in ['preplace_base_tcp','base_tcp']:
   goal=np.array(data[key]);fits=[]
   def error(q):
    t=model.forward(q)
    return np.r_[t[:3,3]-goal[:3,3],.08*Rotation.from_matrix(goal[:3,:3].T@t[:3,:3]).as_rotvec()]
   for seed in seeds:
    f=least_squares(error,np.clip(seed,model.lower_bounds+1e-8,model.upper_bounds-1e-8),bounds=(model.lower_bounds,model.upper_bounds),max_nfev=450,ftol=1e-10,gtol=1e-10,xtol=1e-10)
    e=error(f.x);row={'q':f.x.tolist(),'position_error_m':float(np.linalg.norm(e[:3])),'angle_error_rad':float(np.linalg.norm(e[3:])/.08)}
    if row['position_error_m']<1e-4 and row['angle_error_rad']<.001:
     req=GetStateValidity.Request();req.group_name='right_arm';req.robot_state.is_diff=True
     req.robot_state.joint_state=JointState(name=model.joint_names,position=f.x.tolist())
     attached=AttachedCollisionObject();set_message_fields(attached,ros_fields(data['request_local_attachment']));req.robot_state.attached_collision_objects=[attached]
     fut=client.call_async(req);rclpy.spin_until_future_complete(n,fut,timeout_sec=4)
     if not fut.done() or fut.result() is None:raise RuntimeError('validity_response_missing')
     result=fut.result();row.update(valid=result.valid,contacts=[{'a':c.contact_body_1,'b':c.contact_body_2,'depth':c.depth} for c in result.contacts])
    fits.append(row)
   report['goals'][key]=fits
  (p/'ik_collision_diagnosis.json').write_text(json.dumps(report,indent=2))
  print(json.dumps({key:{'solutions':sum(r['position_error_m']<1e-4 and r['angle_error_rad']<.001 for r in rows),'valid':sum(r.get('valid',False) for r in rows),'best':min(rows,key=lambda r:r['position_error_m']),'contact_pairs':list({(c['a'],c['b']) for r in rows for c in r.get('contacts',[])})} for key,rows in report['goals'].items()}))
 finally:n.destroy_node();rclpy.shutdown()
if __name__=='__main__':main()
