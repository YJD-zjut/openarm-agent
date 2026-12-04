"""Pure offline reference/metrics for one X5 test; no ROS or CAN."""
import sys
from pathlib import Path
import numpy as np
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from src.controllers.serial_chain_kinematics import SerialChainKinematics

def position_ik(model,seed,target):
 q=np.array(seed,dtype=float).copy()
 for _ in range(400):
  error=np.asarray(target)-model.forward(q)[:3,3]
  if np.linalg.norm(error)<1e-5:return q
  j=model.numerical_jacobian(q)[:3];delta=j.T@np.linalg.solve(j@j.T+.05**2*np.eye(3),error);q=np.clip(q+np.clip(delta,-.05,.05),model.lower_bounds,model.upper_bounds)
 raise RuntimeError('Position IK failed; no motion')

def anchored_design(start_nominal,actual_anchor,low_nominal):
 m=SerialChainKinematics.from_urdf_file(ROOT/'generated/v10_bimanual_stock_gravity.urdf','right');anchor=np.asarray(actual_anchor,dtype=float);assert anchor.shape==(3,) and np.isfinite(anchor).all()
 out=position_ik(m,start_nominal,anchor+[.005,0,0]);back=position_ik(m,out,anchor)
 phases=[(0,2,start_nominal,start_nominal),(2,6,start_nominal,out),(6,12,out,out),(12,16,out,back),(16,22,back,back),(22,34,back,low_nominal),(34,40,low_nominal,low_nominal)]
 t=np.linspace(0,40,2001);q=[]
 for tt in t:
  start,end,a,b=next((p for p in phases if p[0]<=tt<p[1]),phases[-1]);s=np.clip((tt-start)/(end-start),0,1);q.append(a+s**3*(10+s*(-15+6*s))*(b-a))
 return t,np.array(q)

def design(low):
 m=SerialChainKinematics.from_urdf_file(ROOT/'generated/v10_bimanual_stock_gravity.urdf','right');raised=low.copy();raised[3]=np.pi/6;goal=raised.copy();target=m.forward(raised)[:3,3]+[.005,0,0]
 for _ in range(400):
  error=target-m.forward(goal)[:3,3]
  if np.linalg.norm(error)<1e-5:break
  j=m.numerical_jacobian(goal)[:3];delta=j.T@np.linalg.solve(j@j.T+.05**2*np.eye(3),error);goal=np.clip(goal+np.clip(delta,-.05,.05),m.lower_bounds,m.upper_bounds)
 else:raise RuntimeError('X5 position IK failed; no motion')
 phases=[(0,2,low,low),(2,14,low,raised),(14,20,raised,raised),(20,24,raised,goal),(24,30,goal,goal),(30,34,goal,raised),(34,40,raised,raised),(40,52,raised,low),(52,58,low,low)]
 t=np.linspace(0,58,2901);q=[]
 for tt in t:
  start,end,a,b=next((p for p in phases if p[0]<=tt<p[1]),phases[-1]);s=np.clip((tt-start)/(end-start),0,1);q.append(a+s**3*(10+s*(-15+6*s))*(b-a))
 return t,np.array(q)

def metrics(rows,actual_anchor=None,anchor_q=None,base_window=(19,20),task_window=(20,40),legs=None):
 t=np.array([float(r['elapsed_s']) for r in rows]);p=np.array([[float(r[f'p{k}_actual']) for k in 'xyz'] for r in rows]);q=np.array([[float(r[f'q_actual{j}']) for j in range(1,8)] for r in rows]);base=(t>=base_window[0])&(t<base_window[1])
 if not np.any(base):return {'completed':False,'reason':'Raised X starting hold not reached'}
 anchor=p[base].mean(0) if actual_anchor is None else np.asarray(actual_anchor);block=(t>=task_window[0])&(t<=task_window[1])
 if not np.any(block):return {'completed':False,'reason':'X motion not reached'}
 result={'completed':bool(t[-1]>=task_window[1]-.1),'encoder_FK_only':True,'actual_anchor_XYZ_m':anchor.tolist(),'start_drift_from_planning_anchor_mm':((p[base].mean(0)-anchor)*1000).tolist(),'Z_excursion_mm_min_max':[float((p[block,2]-anchor[2]).min()*1000),float((p[block,2]-anchor[2]).max()*1000)],'legs':{}}
 for name,start,end,delta in legs or [('X_out',20,30,np.array([.005,0,0])),('X_back',30,40,np.zeros(3))]:
  if t[-1]<end-.1:result['legs'][name]={'completed':False};continue
  late=(t>=end-1)&(t<=end);inc=p[late].mean(0)-anchor;error=np.linalg.norm(p-(anchor+delta),axis=1);window=np.flatnonzero((t>=start)&(t<=end));good=[]
  for i in window:
   tail=window[window>=i]
   if t[tail[-1]]-t[i]>=1 and np.all(error[tail]<=.002):good.append(i)
  result['legs'][name]={'completed':True,'expected_increment_mm':(delta*1000).tolist(),'actual_increment_mm':(inc*1000).tolist(),'relative_goal_error_mm':((delta-inc)*1000).tolist(),'relative_goal_error_norm_mm':float(np.linalg.norm(delta-inc)*1000),'sustained_2mm_time_after_start_s':float(t[good[0]]-start) if good else None}
  if rows and 'px_ref' in rows[0]:
   ref=np.array([[float(r[f'p{k}_ref']) for k in 'xyz'] for r in rows]);absolute=(ref[late]-p[late]).mean(0)*1000
   result['legs'][name].update(absolute_nominal_TCP_error_mm=absolute.tolist(),absolute_nominal_TCP_error_norm_mm=float(np.linalg.norm(absolute)))
 m=SerialChainKinematics.from_urdf_file(ROOT/'generated/v10_bimanual_stock_gravity.urdf','right');rotation=m.forward(q[base].mean(0) if anchor_q is None else np.asarray(anchor_q))[:3,:3];angles=[np.arccos(np.clip((np.trace(rotation.T@m.forward(v)[:3,:3])-1)/2,-1,1)) for v in q[block]];result['actual_orientation_excursion_max_deg']=float(np.degrees(max(angles)))
 return result
