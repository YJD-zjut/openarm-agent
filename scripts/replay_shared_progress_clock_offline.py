#!/usr/bin/env python3
"""Clock/continuity arithmetic on fixed old feedback, never a robot simulation."""
import csv,json,sys
from pathlib import Path
import numpy as np
from analyze_dynamic_synchrony_offline import ROOT,OUT,RUNS,load
from shared_progress_clock_offline import Motion,QuinticReference,OriginalLinearReference,SharedClock
sys.path.insert(0,str(ROOT));from src.controllers.serial_chain_kinematics import SerialChainKinematics
m=SerialChainKinematics.from_urdf_file(ROOT/'generated/v10_bimanual_stock_gravity.urdf','right');summary={}
def make_ref(meta,data):
 rows=list(csv.DictReader((ROOT/meta['reference']).open()));rt=np.array([float(x['time_s']) for x in rows]);rq=np.array([[float(x[f'q{j}']) for j in range(1,8)] for x in rows]);sample=lambda time:np.array([np.interp(time,rt,rq[:,j]) for j in range(7)])
 motions=[Motion(a,b,sample(a),sample(b),True) for a,b,_ in meta['legs']]
 if meta['deadband_mm']==2.:motions.append(Motion(22,34,sample(22),sample(34),False))
 ref=QuinticReference(rq[0],motions,float(np.ceil(data['t'][-1])));difference=max(np.max(abs(ref.sample(time)[0]-q)) for time,q in zip(rt,rq));analytic=bool(difference<1e-10)
 rejected_difference=difference
 if not analytic:
  ref=OriginalLinearReference(rt,rq,motions,float(np.ceil(data['t'][-1])));difference=max(np.max(abs(ref.sample(time)[0]-q)) for time,q in zip(rt,rq))
 assert difference<1e-10,'Original path not reproduced'
 return ref,difference,analytic,rejected_difference

def levers(q):return np.linalg.norm(m.numerical_jacobian(q)[:3],axis=0)
for name,meta in RUNS.items():
 data=load(meta);ref,parity,analytic,rejected=make_ref(meta,data);t=data['t'];actual=data['q_actual'];clock=SharedClock(ref,levers);observer=SharedClock(ref,levers);requests=[]
 # Teacher-forced ORIGINAL clock: read-only trigger association with measured events.
 for i,time in enumerate(t):
  observer.tau=float(time);s=observer.step(actual[i],data['wire'][i],.02 if i==0 else float(t[i]-t[i-1]));requests.append((float(time),s['impact_mm'],s['requested']))
 association=[]
 for start,stop,end in meta['legs']:
  ix=[x for x in requests if start<=x[0]<stop and x[1]>1.]
  association.append({'original_motion_s':[start,stop],'first_requested_slow_s':ix[0][0] if ix else None,'fraction_samples_requesting_slow':len(ix)/max(1,sum(start<=x[0]<stop for x in requests))})
 records=[];q0,v0,acc0=ref.sample(0);records.append([0.,0.,1.,1.,0.,True,*q0,*v0,*acc0]);phase_times={};maxrateacc=0
 for i in range(1,20000):
  real=i*.02;qa=np.array([np.interp(real,t,actual[:,j]) for j in range(7)]);wire=np.array([np.interp(real,t,data['wire'][:,j]) for j in range(7)]);previous=clock.tau;s=clock.step(qa,wire,.02);q,v,acc=ref.sample(s['tau']);dq=v*s['rate'];ddq=acc*s['rate']**2+v*s['alpha_dot_estimate'];maxrateacc=max(maxrateacc,float(abs(ddq).max()));records.append([real,s['tau'],s['rate'],s['requested'],s['impact_mm'],real<=t[-1],*q,*dq,*ddq])
  for j,motion in enumerate(ref.motions):
   if motion.governed:
    if previous<motion.start<=clock.tau:phase_times.setdefault(str(j),{})['start_real_s']=real
    if previous<motion.end<=clock.tau:phase_times.setdefault(str(j),{})['end_real_s']=real
  if clock.tau>=ref.end:break
 else:raise RuntimeError('Clock did not finish despite positive floor')
 arr=np.array(records,dtype=float);assert np.all(np.diff(arr[:,1])>0) and np.all(arr[:,2]>=.35-1e-12) and np.all(arr[:,2]<=1+1e-12);assert abs(arr[0,1])==0 and np.max(abs(arr[0,6:13]-q0))==0
 if analytic:
  for motion in ref.motions:
   for time in [motion.start,motion.end]:
    _,v,acc=ref.sample(time);assert np.max(abs(v))<1e-12 and np.max(abs(acc))<1e-12
 csvpath=OUT/(name+'_clock_ONLY.csv')
 with csvpath.open('w') as f:
  w=csv.writer(f,lineterminator='\n');w.writerow(['real_elapsed_s','virtual_reference_s','rate','requested_rate','increment_lag_impact_mm','within_measured_feedback_interval']+[f'{key}{j}' for key in ['nominal_q','nominal_dq','nominal_ddq'] for j in range(1,8)]);w.writerows(records)
 summary[name]={'original_path_knot_parity_rad':float(parity),'analytic_C2_reference':analytic,'rejected_straight_quintic_path_error_rad':float(rejected) if not analytic else None,'old_linear_velocity_knot_jumps_retained':not analytic,'clock_finished':True,'virtual_end_s':ref.end,'fixed_history_clock_finish_real_s':float(arr[-1,0]),'time_outside_recorded_feedback_s':max(0,float(arr[-1,0]-t[-1])),'rate_min_max':[float(arr[:,2].min()),float(arr[:,2].max())],'max_nominal_speed_rad_s':float(abs(arr[:,13:20]).max()),'max_nominal_acceleration_rad_s2':maxrateacc if analytic else None,'original_clock_trigger_association':association,'counterfactual_phase_times':phase_times,'correction_and_filter_not_modified_or_replayed':True,'no_actual_improvement_predicted':True,'tail_feedback_if_any_is_frozen_last_sample_not_measurement':True}
(OUT/'clock_logic_checks.json').write_text(json.dumps(summary,indent=2)+'\n');print(json.dumps(summary,indent=2))
