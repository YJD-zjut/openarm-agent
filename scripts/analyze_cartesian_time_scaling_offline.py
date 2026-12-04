#!/usr/bin/env python3
"""Files only. Diagnose original feedback; replay clocks, never a simulated plant."""
import csv,json,sys,hashlib
from pathlib import Path
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.backends.backend_pdf import PdfPages
from scipy.interpolate import PchipInterpolator
ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'results/cartesian_outer_loop/time_scaling_offline_20261113';OUT.mkdir(exist_ok=True)
RUNS={
 'X_legacy':('cartesian_X_closed_20261112_01','cartesian_X_closed_guard_20261112_01','X'),
 'X_uniform':('uniform_X_closed_20261113_01','uniform_X_guard_20261113_01','X'),
 'Y_002':('cartesian_Y_closed_20261112_01','cartesian_Y_closed_guard_20261112_01','Y'),
 'Y_001':('cartesian_Y_rate001_20261112_01','cartesian_Y_rate001_guard_20261112_01','Y'),
 'Y_repeat':('cartesian_Y_repeat_20261112_01','cartesian_Y_repeat_guard_20261112_01','Y')}
PHASES={'pre_hold':(10,12),'out_move':(12,20),'out_hold_late':(30,32),'return_move':(32,40),'return_hold_early':(40,42),'return_hold_late':(50,52),'final_hold':(62,64)}
def vector(rows,s):return np.array([[float(x[f'{s}{j}']) for j in range(1,8)] for x in rows])
def write(path,value):path.write_text(json.dumps(value,indent=2)+'\n')
all_metrics={};all_data={};hashes={}
with PdfPages(OUT/'joint_diagnosis.pdf') as pdf:
 for key,(log,can,axis) in RUNS.items():
  path=ROOT/'logs'/f'{log}.csv';canpath=ROOT/'logs'/can/'receiver/raw_can.jsonl';hashes[str(path.relative_to(ROOT))]=hashlib.sha256(path.read_bytes()).hexdigest();hashes[str(canpath.relative_to(ROOT))]=hashlib.sha256(canpath.read_bytes()).hexdigest()
  rows=list(csv.DictReader(path.open()));t=np.array([float(x['elapsed_s']) for x in rows]);wall=np.array([int(x['wall_ns']) for x in rows],dtype=np.int64);a=vector(rows,'q_actual');n=vector(rows,'q_ref');v=vector(rows,'dq_actual');corr=vector(rows,'correction');wire=np.empty_like(a);streams={j:[] for j in range(7)}
  for line in canpath.open():
   r=json.loads(line)
   if r.get('kind')=='command' and 1<=r.get('joint',0)<=7:streams[r['joint']-1].append((r['kernel_realtime_ns'],r['decoded']['q']))
  for j in range(7):
   s=np.array(sorted(streams[j]));idx=np.maximum(0,np.searchsorted(s[:,0],wall,side='right')-1);wire[:,j]=s[idx,1]
  err=wire-a;pos=np.array([[float(x[f'p{k}_actual']) for k in 'xyz'] for x in rows]);masks={k:(t>=lo)&(t<hi) for k,(lo,hi) in PHASES.items()};base=pos[masks['pre_hold']].mean(0);z=(pos[:,2]-base[2])*1000
  phases={}
  for name,mask in masks.items():
   phases[name]={'wire_actual_mean_deg':np.degrees(err[mask].mean(0)).tolist(),'wire_actual_max_abs_deg':np.degrees(abs(err[mask]).max(0)).tolist(),'nominal_actual_mean_deg':np.degrees((n-a)[mask].mean(0)).tolist(),'actual_span_deg':np.degrees(np.ptp(a[mask],axis=0)).tolist(),'wire_span_deg':np.degrees(np.ptp(wire[mask],axis=0)).tolist(),'feedback_velocity_mean_rad_s':v[mask].mean(0).tolist(),'feedback_velocity_max_abs_rad_s':abs(v[mask]).max(0).tolist()}
  b=err[masks['out_hold_late']].mean(0);end=err[masks['final_hold']].mean(0);ids=np.flatnonzero(masks['return_move']);pk=ids[np.argmax(abs(err[ids,3]))];zi=ids[np.argmin(z[ids])]
  sync={}
  for phase,start,stop,hold0,hold1 in [('out',12,20,'pre_hold','out_hold_late'),('return',32,40,'out_hold_late','final_hold')]:
   per={};mask=(t>=start)&(t<=stop);ix=np.flatnonzero(mask)
   for j in range(7):
    p0=a[masks[hold0],j].mean();p1=a[masks[hold1],j].mean();delta=p1-p0;n0=n[ix[0],j];n1=n[ix[-1],j];nd=n1-n0
    entry={'actual_endpoint_delta_deg':float(np.degrees(delta)),'nominal_delta_deg':float(np.degrees(nd))}
    if abs(delta)>=np.radians(.1) and abs(nd)>=np.radians(.1):
     prog=(a[ix,j]-p0)/delta;nom=(n[ix,j]-n0)/nd;cross=np.flatnonzero(prog>=.5);ncross=np.flatnonzero(nom>=.5)
     entry.update(actual_half_progress_s=float(t[ix[cross[0]]]) if len(cross) else None,nominal_half_progress_s=float(t[ix[ncross[0]]]) if len(ncross) else None,progress_at_Z_return_peak=float((a[zi,j]-p0)/delta) if phase=='return' else None)
    else:entry['progress_skipped']='endpoint motion <0.1deg; ratio ill-conditioned'
    per[f'J{j+1}']=entry
   sync[phase]=per
  # settle of joint wire-error toward late hold error (not toward zero)
  suffix=np.maximum.accumulate(abs(err[:,3]-end[3])[::-1])[::-1];settle=np.flatnonzero((t>=40)&(t<=t[-1]-1)&(suffix<=np.radians(.2)))
  metrics={'phases':phases,'return_J4_wire_error_peak_deg':float(np.degrees(err[pk,3])),'return_J4_wire_error_peak_time_s':float(t[pk]),'J4_error_at_Z_peak_deg':float(np.degrees(err[zi,3])),'Z_return_min_mm':float(z[zi]),'Z_return_peak_s':float(t[zi]),'J4_late_final_error_deg':float(np.degrees(end[3])),'J4_pre_return_hold_error_deg':float(np.degrees(b[3])),'J4_peak_excess_vs_late_final_deg':float(np.degrees(err[pk,3]-end[3])),'J4_error_settles_within_0p2deg_of_own_final_s':float(t[settle[0]]) if len(settle) else None,'progress':sync,'only_encoder_FK':True}
  all_metrics[key]=metrics;all_data[key]=(t,n,wire,a,err,z,corr)
  with (OUT/f'{key}_aligned.csv').open('w') as f:
   w=csv.writer(f);w.writerow(['t_s']+[f'{g}{j}' for g in ['nominal','wire','actual','velocity','wire_actual'] for j in range(1,8)]+['Z_mm'])
   for i in range(len(t)):w.writerow([t[i]]+np.concatenate([n[i],wire[i],a[i],v[i],err[i]]).tolist()+[z[i]])
  fig,axs=plt.subplots(7,2,figsize=(15,17),sharex=True)
  for j in range(7):
   for x,label in [(n,'nominal'),(wire,'CAN wire'),(a,'actual')]:axs[j,0].plot(t,np.degrees(x[:,j]),lw=.8,label=label)
   axs[j,0].set_ylabel(f'J{j+1} deg');axs[j,1].plot(t,np.degrees(err[:,j]),label='wire - actual');axs[j,1].plot(t,np.degrees(v[:,j]),alpha=.6,label='feedback deg/s')
   for ax in axs[j]:ax.grid(alpha=.2);ax.legend(fontsize=6,ncol=3)
  for ax in axs.ravel():
   for tm in [12,20,32,40,52]:ax.axvline(tm,color='.65',lw=.6)
  fig.suptitle(key+' | original samples; zero-v telemetry bias retained');fig.tight_layout();fig.savefig(OUT/f'{key}_joint_timeseries.png',dpi=130);pdf.savefig(fig);plt.close(fig)
  fig,axs=plt.subplots(3,1,figsize=(12,9),sharex=True);ix=np.flatnonzero((t>=32)&(t<=40))
  for j in [0,3,6]:
   aa0=a[masks['out_hold_late'],j].mean();aa1=a[masks['final_hold'],j].mean();nn0=n[ix[0],j];nn1=n[ix[-1],j]
   if abs(aa1-aa0)>=np.radians(.1):axs[0].plot(t,(a[:,j]-aa0)/(aa1-aa0),label=f'J{j+1} actual (own endpoints)')
   if abs(nn1-nn0)>=np.radians(.1):axs[0].plot(t,(n[:,j]-nn0)/(nn1-nn0),'--',lw=.7,label=f'J{j+1} nominal')
   axs[1].plot(t,np.degrees(err[:,j]),label=f'J{j+1}')
  axs[2].plot(t,z,label='actual FK Z');axs[0].set_ylabel('return progress');axs[1].set_ylabel('wire - actual deg');axs[2].set_ylabel('Z mm')
  for ax in axs:ax.set_xlim(30,64);ax.grid(alpha=.25);ax.legend(fontsize=7,ncol=3);ax.axvline(40,color='.5',ls='--');ax.axvline(t[zi],color='r',ls=':')
  fig.suptitle(key+' | progress is descriptive, uses observed endpoints');fig.tight_layout();fig.savefig(OUT/f'{key}_progress_Z.png',dpi=150);pdf.savefig(fig);plt.close(fig)
write(OUT/'joint_diagnosis.json',all_metrics);write(OUT/'input_hashes.json',hashes)
# Clock-only replay. Score uses historical wire/actual, not counterfactual tracking.
# Freeze signed initial hold bias; deliberately expose pose-dependent baseline failure.
t,n,w,a,e,z,corr=all_data['X_uniform'];dt=np.r_[.02,np.diff(t)];bias=np.median(e[(t>=10)&(t<12)],axis=0);residual=abs(e-bias)
# Offline illustrative parameters, not deployable gains.
low=np.radians(.5);high=np.radians(1.5);minimum=.35;smooth=.6
severity=np.max(residual[:,[0,3,6]],axis=1);u=np.clip((severity-low)/(high-low),0,1);target=1-(1-minimum)*(u*u*(3-2*u));rate=np.ones(len(t));tau=np.zeros(len(t));phase_scale=np.zeros(len(t))
for i in range(1,len(t)):
 rate[i]=rate[i-1]+(1-np.exp(-dt[i]/smooth))*(target[i]-rate[i-1]);tau[i]=tau[i-1]+.5*(rate[i-1]+rate[i])*dt[i]
assert np.all(np.diff(tau)>0) and rate.min()>=minimum-1e-12 and rate.max()<=1+1e-12
# This interpolation is for OFFLINE continuity inspection only. Production node
# and its reference interpolator have not been modified.
refcsv=ROOT/'results/cartesian_outer_loop/X_closed_existing_reference_20261112.csv';rr=list(csv.DictReader(refcsv.open()));rt=np.array([float(x['time_s']) for x in rr]);rq=np.array([[float(x['q'+str(j)]) for j in range(1,8)] for x in rr]);interp=PchipInterpolator(rt,rq,axis=0);bounded=np.minimum(tau,rt[-1]);qclock=interp(bounded);dqclock=interp.derivative()(bounded)*rate[:,None];dqclock[tau>=rt[-1]]=0
clock={'historical_feedback_only':True,'not_a_robot_simulation':True,'adaptive_offline_only':True,'static_baseline_source':'signed median wire-actual from original10-12s; frozen for this counterexample','score_joints':[1,4,7],'illustrative_threshold_deg':[.5,1.5],'minimum_phase_rate':minimum,'filter_s':smooth,'tau_at_last_history_s':float(tau[-1]),'wall_end_s':float(t[-1]),'minimum_observed_phase_rate':float(rate.min()),'maximum_phase_acceleration_per_s':float(np.max(abs(np.diff(rate)/np.diff(t)))),'max_q_step_rad':float(abs(np.diff(qclock,axis=0)).max()),'recorded_final_hold_phase_rate_mean':float(rate[t>=52].mean()),'mean_abs_static_change_J4_deg':float(np.degrees(np.mean(e[t>=52,3])-bias[3])),'feedback_outside_recording_extrapolated':False,'reference_C1_PCHIP_used_offline_only':True}
with (OUT/'adaptive_clock_replay.csv').open('w') as f:
 w=csv.writer(f);w.writerow(['wall_s','tau_s','phase_rate','requested_rate','historical_excess_score_deg']+[f'q{i}' for i in range(1,8)]+[f'dq{i}' for i in range(1,8)])
 for i in range(len(t)):w.writerow([t[i],tau[i],rate[i],target[i],np.degrees(severity[i])]+qclock[i].tolist()+dqclock[i].tolist())
fig,axs=plt.subplots(4,1,figsize=(12,11),sharex=True);axs[0].plot(t,t,label='wall');axs[0].plot(t,tau,label='adaptive phase');axs[0].legend();axs[0].set_ylabel('s');axs[1].plot(t,rate,label='filtered phase rate');axs[1].plot(t,target,alpha=.5,label='requested');axs[1].legend();axs[2].plot(t,np.degrees(severity));axs[2].set_ylabel('excess score deg')
for j in [0,3,6]:axs[3].plot(t,np.degrees(dqclock[:,j]),label=f'J{j+1}')
axs[3].legend();axs[3].set_ylabel('nominal deg/s');axs[3].set_xlabel('historical wall s')
for ax in axs:ax.grid(alpha=.25)
fig.suptitle('Clock-only counterfactual; original feedback is NOT new response');fig.tight_layout();fig.savefig(OUT/'adaptive_clock_replay.png',dpi=160);plt.close(fig);write(OUT/'adaptive_clock_metrics.json',clock)
# Improved shadow input: causal baseline from the preceding archived hold.
# This uses archived phase labels solely to construct a recorded error signal;
# they MUST NOT be mistaken for the new live phase or for a coupled plant replay.
bias_live=np.median(e[(t>=10)&(t<12)],axis=0);rate2=np.ones(len(t));tau2=np.zeros(len(t));target2=np.ones(len(t));score2=np.zeros(len(t));btrace=[]
for i in range(len(t)):
 archival_moving=(12<=t[i]<20) or (32<=t[i]<40)
 # Only adapt bias in a past 1s window of an archived hold with measured
 # actual span <.003 and wire span <2 codes, never use future final residual.
 ids=np.flatnonzero((t>=t[i]-1)&(t<=t[i]))
 if not archival_moving and len(ids)>=45 and (t[i]<12 or 21<=t[i]<32 or t[i]>=41):
  if np.max(np.ptp(a[ids],axis=0))<.003 and np.max(np.ptp(all_data['X_uniform'][2][ids],axis=0))<2*25/65535:
   bias_live=np.median(e[ids],axis=0)
 score2[i]=np.max(abs(e[i,[0,3,6]]-bias_live[[0,3,6]]));u2=np.clip((score2[i]-low)/(high-low),0,1)
 target2[i]=1-(1-minimum)*(u2*u2*(3-2*u2)) if archival_moving else 1.
 if i:
  rate2[i]=rate2[i-1]+(1-np.exp(-dt[i]/smooth))*(target2[i]-rate2[i-1]);tau2[i]=tau2[i-1]+.5*(rate2[i-1]+rate2[i])*dt[i]
 btrace.append(bias_live.copy())
assert np.all(np.diff(tau2)>0) and np.min(rate2)>=minimum-1e-12
q2=interp(np.minimum(tau2,rt[-1]));dq2=interp.derivative()(np.minimum(tau2,rt[-1]))*rate2[:,None];dq2[tau2>=rt[-1]]=0
improved={'shadow_only':True,'trigger_uses_archived_phases_not_counterfactual_live_phase':True,'no_new_motor_response_or_completion_prediction':True,'tau_at_history_end_s':float(tau2[-1]),'rate_at_history_end':float(rate2[-1]),'minimum_rate':float(rate2.min()),'baseline_update_uses_past_only':True,'restored_rate_over_0p99_first_after40_s':float(t[np.flatnonzero((t>=40)&(rate2>.99))[0]]) if np.any((t>=40)&(rate2>.99)) else None}
write(OUT/'adaptive_recovery_shadow_metrics.json',improved)
with (OUT/'adaptive_recovery_shadow.csv').open('w') as f:
 writer=csv.writer(f);writer.writerow(['wall_s','shadow_tau_s','rate','requested','score_deg']+[f'bias{j}_rad' for j in range(1,8)])
 for i in range(len(t)):writer.writerow([t[i],tau2[i],rate2[i],target2[i],np.degrees(score2[i])]+btrace[i].tolist())
fig,axs=plt.subplots(3,1,figsize=(12,9),sharex=True);axs[0].plot(t,tau,label='frozen baseline counterexample');axs[0].plot(t,tau2,label='hold-aware shadow');axs[0].plot(t,t,'--',label='original clock');axs[0].legend();axs[1].plot(t,rate,label='frozen');axs[1].plot(t,rate2,label='hold-aware');axs[1].legend();axs[1].set_ylabel('phase rate');axs[2].plot(t,np.degrees(score2),label='causal archived excess error');axs[2].legend();axs[2].set_ylabel('deg')
for ax in axs:ax.grid(alpha=.25)
fig.suptitle('Shadow clock arithmetic only; NOT adaptive robot response');fig.tight_layout();fig.savefig(OUT/'adaptive_recovery_shadow.png',dpi=160);plt.close(fig)

# Fixed-duration candidates only retimestamp identical q samples; no path edits.
fixed={}
for duration in [12.,16.]:
 ratio=duration/8;newt=rt.copy();s1=(rt>=12)&(rt<20);s2=(rt>=20)&(rt<32);s3=(rt>=32)&(rt<40);s4=rt>=40
 newt[s1]=12+(rt[s1]-12)*ratio;newt[s2]=12+duration+(rt[s2]-20);newt[s3]=24+duration+(rt[s3]-32)*ratio;newt[s4]=24+2*duration+(rt[s4]-40)
 assert np.all(np.diff(newt)>0) and newt[0]==0
 path=OUT/f'X_fixed_{int(duration)}s_reference_OFFLINE.csv'
 with path.open('w') as f:
  writer=csv.writer(f,lineterminator="\n");writer.writerow(['time_s']+[f'q{i}' for i in range(1,8)]);writer.writerows([[float(tt),*qq.tolist()] for tt,qq in zip(newt,rq)])
 fixed[str(int(duration))]={'motion_leg_s':duration,'path_values_bit_identical':True,'initial_hold_s':12,'middle_hold_s':12,'return_hold_s':12,'extra_hold_s':12,'finite_total_s':float(newt[-1]+12),'speed_scale':8/duration,'smooth_acceleration_scale':(8/duration)**2,'source_knots':len(rt),'strictly_increasing_timestamps':True,'min_step_s':float(np.diff(newt).min()),'max_step_s':float(np.diff(newt).max()),'sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'executed':False}
write(OUT/'fixed_time_candidates.json',fixed)
print(json.dumps({k:{x:v for x,v in y.items() if x not in ['phases','progress']} for k,y in all_metrics.items()},indent=2));print(json.dumps(clock,indent=2));print(json.dumps(fixed,indent=2))
