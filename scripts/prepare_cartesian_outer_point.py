#!/usr/bin/env python3
"""Position-only vendor IK + quintic joint feedforward. Offline, no ROS/CAN."""
import argparse,csv,hashlib,json,sys
from pathlib import Path
import numpy as np
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from src.controllers.serial_chain_kinematics import SerialChainKinematics
p=argparse.ArgumentParser();p.add_argument('--side',choices=['left','right'],required=True);p.add_argument('--start-reference',required=True,help='JSON array of seven retained command angles; NOT a new zero/reset');p.add_argument('--delta-mm',nargs=3,type=float,required=True);p.add_argument('--ramp-seconds',type=float,default=8);p.add_argument('--hold-seconds',type=float,default=12);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
m=SerialChainKinematics.from_urdf_file(ROOT/'generated/v10_bimanual_stock_gravity.urdf',a.side)
q0=np.array(json.loads(a.start_reference),dtype=float);assert q0.shape==(7,) and np.isfinite(q0).all() and m.within_limits(q0)
assert np.isfinite(a.delta_mm).all() and a.ramp_seconds>0 and a.hold_seconds>=0
q=q0.copy();target=m.forward(q0)[:3,3]+np.array(a.delta_mm)/1000
for k in range(400):
 error=target-m.forward(q)[:3,3]
 if np.linalg.norm(error)<1e-5:break
 j=m.numerical_jacobian(q)[:3];step=j.T@np.linalg.solve(j@j.T+.05**2*np.eye(3),error);q=np.clip(q+np.clip(step,-.05,.05),m.lower_bounds,m.upper_bounds)
else:raise SystemExit('Position IK did not converge')
rows=[]
# Initial 12s hold, out, 12s hold, back, final 12s hold: references continuous.
for t in np.arange(0,12+2*a.ramp_seconds+2*a.hold_seconds+.01,.02):
 if t<12:u=0
 elif t<12+a.ramp_seconds:
  z=(t-12)/a.ramp_seconds;u=z**3*(10+z*(-15+6*z))
 elif t<12+a.ramp_seconds+a.hold_seconds:u=1
 elif t<12+2*a.ramp_seconds+a.hold_seconds:
  z=(t-12-a.ramp_seconds-a.hold_seconds)/a.ramp_seconds;u=1-z**3*(10+z*(-15+6*z))
 else:u=0
 rows.append([float(t),*(q0+u*(q-q0)).tolist()])
if a.output.exists():raise SystemExit('Output exists')
a.output.parent.mkdir(exist_ok=True,parents=True)
with a.output.open('w',newline='') as f:w=csv.writer(f,lineterminator='\n');w.writerow(['time_s']+[f'q{i}' for i in range(1,8)]);w.writerows(rows)
values=np.array(rows);dq=np.diff(values[:,1:],axis=0)/.02;ddq=np.diff(dq,axis=0)/.02
manifest={'offline_only':True,'execution_authorized':False,'side':a.side,'start_reference':q0.tolist(),'target_xyz_m':target.tolist(),'goal_q':q.tolist(),'ik_error_m':float(np.linalg.norm(error)),'max_velocity_rad_s':np.max(np.abs(dq),axis=0).tolist(),'max_acceleration_rad_s2':np.max(np.abs(ddq),axis=0).tolist(),'sha256':hashlib.sha256(a.output.read_bytes()).hexdigest(),'note':'Compare dynamics with existing approved limits and bind fresh initial actual state/retained wire reference before motion. IK controls translation only; inspect orientation along this new plan.'}
a.output.with_suffix('.manifest.json').write_text(json.dumps(manifest,indent=2)+'\n');print(json.dumps(manifest,indent=2))
