"""Offline left comparison design. No motor I/O; explicit initial J4 boundary review."""
import sys,json,hashlib
from pathlib import Path
import numpy as np
from scipy.optimize import least_squares
from scipy.spatial.transform import Rotation
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'src'))
from controllers.serial_chain_kinematics import SerialChainKinematics

def main():
 out=ROOT/'results/mit_diagnosis_20261111/left_offline_plan';out.mkdir(exist_ok=False)
 st=json.loads((ROOT/'logs/left_comparison_startup_20261111_01/result.json').read_text());assert st['passed'];start=np.array(st['reference']);actual=np.array([st['independent_last10s'][str(j)]['end'] for j in range(1,8)])
 k=SerialChainKinematics.from_urdf_file(ROOT/'generated/v10_bimanual_stock_gravity.urdf','left');goal=start.copy();goal[3]=.3;assert k.within_limits(goal,.02)
 ts=np.arange(1801)*.02;u=np.minimum(ts/24,1);s=10*u**3-15*u**4+6*u**5;Q=start+s[:,None]*(goal-start);v=np.gradient(Q,.02,axis=0);acc=np.gradient(v,.02,axis=0)
 assert abs(v).max()<.05 and abs(acc).max()<.02
 low=k.lower_bounds.copy();low[3]=min(low[3],start[3],actual[3]);assert np.all(Q>=low) and np.all(Q<=k.upper_bounds);assert np.all(np.diff(Q[:,3])>=-1e-12)
 samples=[{'t':round(float(t),8),'q':q.tolist(),'phase':'entry' if t<24 else 'hold'} for t,q in zip(ts,Q)]
 entry={'offline_only':True,'execution_allowed':False,'side':'left','duration_sec':36,'motion_sec':24,'hold_sec':12,'samples':samples,'start_reference':start.tolist(),'start_actual':actual.tolist(),'goal':goal.tolist(),'peak_ref_speed':float(abs(v).max()),'peak_ref_acceleration':float(abs(acc).max()),'boundary_exception_requires_review':{'joint':4,'start_rad':float(start[3]),'model_lower_rad':0,'policy':'Retain inherited negative start, allow only monotone increasing J4 reference; latch actual model lower bound after crossing. Never decrease inherited actual lower envelope. No zero reset.'},'normal_hard_limit_start_pass':False,'other_joints_unchanged':True,'gains_changed':False,'gravity_feedforward':False,'maximum_executions':1}
 (out/'entry.json').write_text(json.dumps(entry,indent=2))
 T=k.forward(goal);waypoints={0:goal};previous=goal
 for mm in range(1,21):
  xyz=T[:3,3]+[0,mm*.001,0]
  def fun(q):
   F=k.forward(q);return np.r_[(F[:3,3]-xyz)*10,Rotation.from_matrix(T[:3,:3].T@F[:3,:3]).as_rotvec(),.001*(q-previous)]
  r=least_squares(fun,previous,bounds=(k.lower_bounds+.02,k.upper_bounds-.02),max_nfev=300,xtol=1e-11,ftol=1e-11,gtol=1e-11);assert np.linalg.norm(k.forward(r.x)[:3,3]-xyz)<.00005;waypoints[mm]=r.x;previous=r.x
 # Frozen joint interpolation between small Cartesian IK knots, reverses exact same references.
 rows=[];elapsed=0.
 for name,a,b,dur in [('initial_hold',0,0,12),('forward5',0,5,4),('forward5_hold',5,5,24),('forward20',5,20,6),('end20_hold',20,20,12),('return5',20,5,6),('return5_hold',5,5,24),('return0',5,0,4),('final_hold',0,0,12)]:
  for t in np.arange(0,dur,.02):
   z=t/dur;f=10*z**3-15*z**4+6*z**5;mm=a+(b-a)*f;i=int(np.floor(mm));i=min(i,19);q=waypoints[i]+(mm-i)*(waypoints[i+1]-waypoints[i]);rows.append({'t':round(elapsed+float(t),8),'phase':name,'q':q.tolist()})
  elapsed+=dur
 rows.append({'t':elapsed,'phase':'final_hold','q':goal.tolist()});Y=np.array([r['q'] for r in rows]);yv=np.gradient(Y,.02,axis=0);ya=np.gradient(yv,.02,axis=0);assert np.all(Y>=k.lower_bounds+.02) and np.all(Y<=k.upper_bounds-.02);assert abs(yv).max()<.05 and abs(ya).max()<.02
 summary={'entry_sha256':hashlib.sha256((out/'entry.json').read_bytes()).hexdigest(),'Y_duration':elapsed,'Y_peak_speed':float(abs(yv).max()),'Y_peak_acceleration':float(abs(ya).max()),'Y_goal_xyz_m':k.forward(waypoints[20])[:3,3].tolist(),'Y_start_xyz_m':T[:3,3].tolist(),'post_entry_fresh_rebinding_required':True,'Y_execution_allowed':False,'limitations':['Low posture comparison, not matched high right-arm pose.','Left gravity FF off; compare qualitative phenomenon with explicit configuration difference.','J4 initial model limit violation retained in entry review, not marked normal limit pass.']}
 (out/'Y_design.json').write_text(json.dumps({'samples':rows,'summary':summary},indent=2));print(json.dumps(summary,indent=2))
if __name__=='__main__':main()
