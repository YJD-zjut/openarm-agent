"""Offline multistart IK diagnosis using hard URDF bounds; no command publishers."""
import argparse,json
from pathlib import Path
import numpy as np
from scipy.optimize import least_squares, minimize
from scipy.spatial.transform import Rotation
from controllers.serial_chain_kinematics import SerialChainKinematics


def main():
 p=argparse.ArgumentParser();p.add_argument('directory',type=Path);p.add_argument('--starts',type=int,default=24);a=p.parse_args()
 m=SerialChainKinematics.from_urdf_file('generated/v10_bimanual_stock_gravity.urdf','right')
 data=json.loads((a.directory/'result.json').read_text());row=data['rows'][0]
 fixed=[]
 for j in m.chain:
  t=np.eye(4);t[:3,:3]=Rotation.from_euler('xyz',j.origin.rpy or [0,0,0]).as_matrix();t[:3,3]=j.origin.xyz
  axis=np.array(j.axis or [0,0,1],float);axis/=np.linalg.norm(axis)
  k=np.array([[0,-axis[2],axis[1]],[axis[2],0,-axis[0]],[-axis[1],axis[0],0]])
  fixed.append((t,m.joint_names.index(j.name) if j.name in m.joint_names else None,k,k@k))
 def fk(q):
  t=np.eye(4)
  for f,i,k,kk in fixed:
   t=t@f
   if i is not None:
    r=np.eye(4);r[:3,:3]=np.eye(3)+np.sin(q[i])*k+(1-np.cos(q[i]))*kk;t=t@r
  return t
 pre=json.loads((a.directory/'native_current_pregrasp.json').read_text())['points'][-1]['positions']
 assert np.max(np.abs(fk(pre)-m.forward(pre)))<1e-10
 lo,hi=m.lower_bounds,m.upper_bounds;rng=np.random.default_rng(2911)
 seeds=[np.array(pre),(lo+hi)/2]+[rng.uniform(lo,hi) for _ in range(a.starts-2)]
 report={'model':'generated/v10_bimanual_stock_gravity.urdf','additional_joint_margin_rad':0,'motion_commands':0,'seed':2911,'starts':a.starts,'goals':{}}
 for name in ['pregrasp','grasp']:
  goal=np.array(row['key_tcp_poses'][name]);answers=[]
  def residual(q):
   t=fk(q);return np.r_[t[:3,3]-goal[:3,3],.15*Rotation.from_matrix(goal[:3,:3].T@t[:3,:3]).as_rotvec()]
  for seed in seeds:
   opt=least_squares(residual,np.clip(seed,lo+1e-9,hi-1e-9),bounds=(lo,hi),max_nfev=400,ftol=1e-11,xtol=1e-11,gtol=1e-11)
   t=fk(opt.x);margin=np.minimum(opt.x-lo,hi-opt.x)
   answers.append({'q_rad':opt.x.tolist(),'position_error_mm':float(np.linalg.norm(t[:3,3]-goal[:3,3])*1000),'orientation_error_deg':float(np.linalg.norm(Rotation.from_matrix(goal[:3,:3].T@t[:3,:3]).as_rotvec())*180/np.pi),'residual_norm':float(np.linalg.norm(residual(opt.x))),'margins_deg':np.rad2deg(margin).tolist(),'near_bound_joints':[i+1 for i,x in enumerate(margin) if x<1e-4]})
  answers.sort(key=lambda x:x['residual_norm']);report['goals'][name]={'target':goal.tolist(),'solutions':answers};print(name,answers[0],flush=True)
 if 'grasp' in report['goals']:
  goal=np.array(row['key_tcp_poses']['grasp'])
  def angle_cost(q):return float(np.sum(Rotation.from_matrix(goal[:3,:3].T@fk(q)[:3,:3]).as_rotvec()**2))
  candidates=[]
  for answer in report['goals']['grasp']['solutions'][:4]:
   opt=minimize(angle_cost,answer['q_rad'],method='SLSQP',bounds=list(zip(lo,hi)),constraints=[{'type':'eq','fun':lambda q:fk(q)[:3,3]-goal[:3,3]}],options={'maxiter':400,'ftol':1e-12})
   t=fk(opt.x)
   candidates.append({'solver_success':bool(opt.success),'position_error_mm':float(np.linalg.norm(t[:3,3]-goal[:3,3])*1000),'orientation_change_deg':float(np.sqrt(angle_cost(opt.x))*180/np.pi),'q_rad':opt.x.tolist(),'T_base_tcp':t.tolist(),'note':'Changed orientation diagnostic, not an approved grasp or motion'})
  report['same_position_adjusted_orientation_candidates']=candidates
  print('adjusted_orientation',candidates[0],flush=True)
 (a.directory/'hard_bounds_multistart_ik.json').write_text(json.dumps(report,indent=2))
if __name__=='__main__':main()
