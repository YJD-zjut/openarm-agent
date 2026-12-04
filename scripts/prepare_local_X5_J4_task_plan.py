#!/usr/bin/env python3
"""Offline only: existing position IK and J4 hold-loop task review. No ROS/CAN."""
import csv,json,sys,hashlib
from pathlib import Path
import numpy as np
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT));sys.path.insert(0,str(ROOT/'scripts'))
from src.controllers.serial_chain_kinematics import SerialChainKinematics
from position_code_math import intended_position_code
out=ROOT/'results/local_XY_next_review_20261113';state=json.loads((ROOT/'generated/j4_terminal_test/last_j4_hold_state.json').read_text());m=SerialChainKinematics.from_urdf_file(ROOT/'generated/v10_bimanual_stock_gravity.urdf','right');low=np.array(state['nominal_q']);raised=low.copy();raised[3]=np.pi/6;goal=raised.copy();p0=m.forward(raised)[:3,3];target=p0+np.array([.005,0,0])
for k in range(400):
 e=target-m.forward(goal)[:3,3]
 if np.linalg.norm(e)<1e-5:break
 j=m.numerical_jacobian(goal)[:3];dq=j.T@np.linalg.solve(j@j.T+.05**2*np.eye(3),e);goal=np.clip(goal+np.clip(dq,-.05,.05),m.lower_bounds,m.upper_bounds)
else:raise RuntimeError('X5 IK failed')
phases=[('initial_hold',0,2,low,low),('raise',2,14,low,raised),('raised_hold',14,20,raised,raised),('X_out',20,24,raised,goal),('X_hold',24,30,goal,goal),('X_back',30,34,goal,raised),('return_hold',34,40,raised,raised),('park',40,52,raised,low),('park_hold',52,58,low,low)]
t=np.linspace(0,58,2901);qs=[]
for tt in t:
 name,start,end,a,b=next((x for x in phases if x[1]<=tt<x[2]),phases[-1]);s=np.clip((tt-start)/(end-start),0,1);w=s**3*(10+s*(-15+6*s));qs.append(a+w*(b-a))
q=np.array(qs);assert all(m.within_limits(x) for x in q);v=np.gradient(q,t,axis=0);acc=np.gradient(v,t,axis=0);assert np.max(abs(v))<.18 and np.max(abs(acc))<.1
raw=q[0].copy();raw[3]+=state['correction_rad'];assert [intended_position_code(x) for x in raw]==[intended_position_code(x) for x in state['wire_q']]
ref=out/'X5_J4_only_OFFLINE_REFERENCE.csv'
with ref.open('w') as f:
 w=csv.writer(f,lineterminator='\n');w.writerow(['time_s']+[f'q{i}' for i in range(1,8)]);w.writerows(zip(t,*q.T))
path=(t>=20)&(t<=40);xyz=np.array([m.forward(x)[:3,3] for x in q[path]]);r0=m.forward(raised)[:3,:3];angles=[np.arccos(np.clip((np.trace(r0.T@m.forward(x)[:3,:3])-1)/2,-1,1)) for x in q[path]]
plan={'status':'OFFLINE_ONLY_NOT_LIVE_BOUND_NO_MOTION','hardware_executed':False,'specific_motion_confirmation_required':True,'fresh_initial_binding_required':True,'source_state':state,'controller':'existing forward_position; Cartesian mode open; J4 hold outer only; both-direction withdrawal; no Cartesian outer accumulator','reference':str(ref),'reference_sha256':hashlib.sha256(ref.read_bytes()).hexdigest(),'duration_s':58,'hold_windows_s':[14,20,24,30,34,40,52,58],'initial_withdraw_start_s':2,'nominal_raise_q':raised.tolist(),'nominal_X5_q':goal.tolist(),'X5_IK_error_mm':float(np.linalg.norm(e)*1000),'X5_nominal_Z_min_max_mm':[(xyz[:,2].min()-p0[2])*1000,(xyz[:,2].max()-p0[2])*1000],'X5_nominal_orientation_max_deg':float(np.degrees(max(angles))),'max_reference_velocity_rad_s':float(np.max(abs(v))),'max_reference_acceleration_rad_s2':float(np.max(abs(acc))),'phases':[{'name':n,'start_s':a,'end_s':b} for n,a,b,_,_ in phases],'all_joint_limits_passed':True,'warm_initial_wire_codes_match':True,'automatic_next_Y':False,'unchanged_parameters':['MIT','native gravity','correction rate .01rad/s','cap .08rad','deadband 1mm equivalent','existing monitor gates']}
(out/'X5_finite_plan.json').write_text(json.dumps(plan,indent=2)+'\n');print(json.dumps({k:plan[k] for k in ['status','duration_s','X5_IK_error_mm','X5_nominal_Z_min_max_mm','X5_nominal_orientation_max_deg','max_reference_velocity_rad_s','max_reference_acceleration_rad_s2','warm_initial_wire_codes_match']},indent=2))
