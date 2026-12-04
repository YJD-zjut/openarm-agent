#!/usr/bin/env python3
"""Raw historical files only: joint onset/progress/holding diagnosis. No ROS/CAN I/O."""
import csv,json,hashlib,sys
from pathlib import Path
import numpy as np
ROOT=Path(__file__).resolve().parents[1];OUT=ROOT/'results/dynamic_synchrony_20261113';OUT.mkdir(exist_ok=True)
RUNS={
 'X5_actual_anchor':{'csv':'logs/cartesian_X5_shared_20261113_173651/local/motion.csv','can':'logs/cartesian_X5_shared_20261113_173651/local/guard/receiver/raw_can.jsonl','reference':'logs/cartesian_X5_shared_20261113_173651/local/reference.csv','legs':[(2,6,12),(12,16,22)],'deadband_mm':2.,'note':'new low/right J4~30deg; actual anchored, 4s movements'},
 'X20_uniform8':{'csv':'logs/uniform_X_closed_20261113_01.csv','can':'logs/uniform_X_guard_20261113_01/receiver/raw_can.jsonl','reference':'results/cartesian_outer_loop/X_closed_existing_reference_20261112.csv','legs':[(12,20,32),(32,40,52)],'deadband_mm':1.,'note':'older raised posture, uniform correction; 8s movements'},
 'X20_fixed12':{'csv':'logs/fixed12_X_closed_20261113_01.csv','can':'logs/fixed12_X_guard_20261113_01/receiver/raw_can.jsonl','reference':'results/cartesian_outer_loop/time_scaling_offline_20261113/X_fixed_12s_reference_OFFLINE.csv','legs':[(12,24,36),(36,48,60)],'deadband_mm':1.,'note':'older raised posture, unmatched initial state, 12s movements; not paired causal comparison'}}
CODE=25/65535

def load(meta):
 rows=list(csv.DictReader((ROOT/meta['csv']).open()));t=np.array([float(r['elapsed_s']) for r in rows]);wall=np.array([int(r['wall_ns']) for r in rows],dtype=np.int64);origin=int(np.median(wall-np.rint(t*1e9).astype(np.int64)))
 data={'rows':rows,'t':t,'wall':wall,'origin':origin}
 for key in ['q_ref','q_actual','q_cmd','dq_actual','correction','dq_filtered']:data[key]=np.array([[float(r[f'{key}{j}']) for j in range(1,8)] for r in rows])
 data['p']=np.array([[float(r[f'p{k}_actual']) for k in 'xyz'] for r in rows]);data['pn']=np.array([[float(r[f'p{k}_ref']) for k in 'xyz'] for r in rows]);streams={(kind,j):[] for kind in ['command','actual'] for j in range(7)}
 for line in (ROOT/meta['can']).open():
  row=json.loads(line);key=(row.get('kind'),row.get('joint',0)-1)
  if key in streams:
   d=row['decoded'];streams[key].append((row['kernel_realtime_ns'],d['q'],d.get('v',0.),d.get('effort',np.nan)))
 data['raw']={}
 for key,values in streams.items():
  stamps=np.array([x[0] for x in values],dtype=np.int64);x=np.array([v[1:] for v in values]);rt=(stamps-origin)/1e9;data['raw'][key]=(rt,x)
 wire=[]
 for j in range(7):
  st,x=data['raw']['command',j];ix=np.maximum(0,np.searchsorted(st,t,side='right')-1);wire.append(x[ix,0])
 data['wire']=np.array(wire).T;return data

def first_persistent(t,values,baseline,direction,threshold,start,end):
 ix=np.flatnonzero((t>=start)&(t<end));delta=direction*(values-baseline)
 for i in ix:
  if i+2<len(t) and t[i+2]<end and np.all(delta[i:i+3]>=threshold-1e-12):return float(t[i])
 return None

def first_cross(t,v,threshold,start,end):
 ix=np.flatnonzero((t>=start)&(t<end)&(v>=threshold));return float(t[ix[0]]) if len(ix) else None

def diagnose(data,meta):
 t=data['t'];a=data['q_actual'];n=data['q_ref'];w=data['wire'];phases={}
 for name,(start,stop,end) in zip(['out','return'],meta['legs']):
  pre=(t>=start-1)&(t<start);post=(t>=end-1)&(t<end);motion=(t>=start)&(t<stop);early=(t>=stop)&(t<stop+1);p0=data['p'][pre].mean(0);ids=np.flatnonzero(motion);z=data['p'][:,2]-p0[2];pospeak=ids[np.argmax(z[ids])];negpeak=ids[np.argmin(z[ids])];joint={}
  for j in range(7):
   n0=n[pre,j].mean();n1=n[post,j].mean();delta=n1-n0;direction=float(np.sign(delta));rt,ra=data['raw']['actual',j];wt,ww=data['raw']['command',j];before=(rt>=start-1)&(rt<start);beforew=(wt>=start-1)&(wt<start);a0=float(np.median(ra[before,0]));w0=float(np.median(ww[beforew,0]));span=float(np.ptp(ra[before,0]));threshold=max(2*CODE,span+CODE);wire_span=float(np.ptp(ww[beforew,0]));wire_threshold=max(2*CODE,wire_span+CODE)
   if abs(delta)<.1*np.pi/180:joint[f'J{j+1}']={'nominal_change_deg':float(np.degrees(delta)),'progress_skipped':'nominal change below0.1deg, ratio unreliable'};continue
   reference_start=first_persistent(t,n[:,j],n0,direction,CODE,start,stop);wire_start=first_persistent(wt,ww[:,0],w0,direction,wire_threshold,start,end);actual_start=first_persistent(rt,ra[:,0],a0,direction,threshold,start,end)
   # Approximately100ms code-derived velocities; retain original telemetry separately.
   past=np.searchsorted(rt,rt-.1,side='right')-1;valid=(past>=0)&(rt>=start)&(rt<end);cur=np.flatnonzero(valid);pv=(ra[cur,0]-ra[past[cur],0])/(rt[cur]-rt[past[cur]]);pt=rt[cur];moving=(pt<stop);directional=direction*pv;active_velocity=directional>2*CODE/.1
   amotion=(rt>=start)&(rt<stop);err=w[:,j]-a[:,j];aend=float(a[post,j].mean());rawprog=(a[:,j]-a0)/delta;observed_delta=aend-a0;observed_prog=(a[:,j]-a0)/observed_delta if abs(observed_delta)>=.1*np.pi/180 and observed_delta*delta>0 else np.full(len(t),np.nan);nomprog=(n[:,j]-n0)/delta
   joint[f'J{j+1}']={'nominal_change_deg':float(np.degrees(delta)),'actual_change_at_motion_end_deg':float(np.degrees(np.interp(stop,t,a[:,j])-a0)),'actual_change_at_late_hold_deg':float(np.degrees(observed_delta)),'pre_actual_span_codes':span/CODE,'late_actual_direction_matches_nominal':bool(observed_delta*delta>0),'wire_increment_from_pre_to_late_deg':float(np.degrees(w[post,j].mean()-w[pre,j].mean())),'actual_detection_threshold_deg':float(np.degrees(threshold)),'reference_first_1code_time_s':reference_start,'wire_first_departure_time_s':wire_start,'actual_first_resolvable_time_s':actual_start,'actual_delay_from_phase_start_s':None if actual_start is None else actual_start-start,'actual_delay_from_reference_code_s':None if actual_start is None or reference_start is None else actual_start-reference_start,'actual_delay_from_wire_departure_s':None if actual_start is None or wire_start is None else actual_start-wire_start,'code_velocity_100ms_motion_peak_rad_s':float(directional[moving].max()) if np.any(moving) else None,'code_velocity_100ms_active_median_rad_s':float(np.median(directional[active_velocity])) if np.any(active_velocity) else None,'code_velocity_motion_peak_time_s':float(pt[np.flatnonzero(moving)[np.argmax(directional[moving])]]) if np.any(moving) else None,'code_velocity_phase_peak_rad_s':float(directional.max()),'code_velocity_phase_peak_time_s':float(pt[np.argmax(directional)]),'stationary_100ms_fraction_during_motion':float(np.mean(abs(pv[moving])<=2*CODE/.1)) if np.any(moving) else None,'position_velocity_quantization_uncertainty_rad_s':CODE/.1,'reported_velocity_motion_peak_abs_rad_s':float(abs(ra[amotion,1]).max()),'nominal_peak_speed_rad_s':float(np.max(abs(np.gradient(n[:,j],t)[motion]))),'nominal_half_progress_s':first_cross(t,nomprog,.5,start,end),'actual_observed_endpoint_half_progress_s':first_cross(t,observed_prog,.5,start,end),'progress_at_positive_Z_peak':{'nominal':float(nomprog[pospeak]),'actual_increment_over_nominal_increment':float(rawprog[pospeak]),'actual_over_observed_final_increment':float(observed_prog[pospeak]) if np.isfinite(observed_prog[pospeak]) else None},'progress_at_negative_Z_peak':{'nominal':float(nomprog[negpeak]),'actual_increment_over_nominal_increment':float(rawprog[negpeak]),'actual_over_observed_final_increment':float(observed_prog[negpeak]) if np.isfinite(observed_prog[negpeak]) else None},'pre_wire_minus_actual_deg':float(np.degrees(err[pre].mean())),'late_wire_minus_actual_deg':float(np.degrees(err[post].mean())),'early_hold_wire_minus_actual_deg':float(np.degrees(err[early].mean())),'actual_change_early_to_late_hold_deg':float(np.degrees(a[post,j].mean()-a[early,j].mean())),'wire_change_early_to_late_hold_deg':float(np.degrees(w[post,j].mean()-w[early,j].mean())),'late_actual_span_codes':float(np.ptp(a[post,j])/CODE)}
  phases[name]={'motion_s':[start,stop],'late_hold_s':[end-1,end],'positive_Z_peak':{'time_s':float(t[pospeak]),'delta_mm':float(z[pospeak]*1000)},'negative_Z_peak':{'time_s':float(t[negpeak]),'delta_mm':float(z[negpeak]*1000)},'joints':joint}
 result={'conditions':meta,'phases':phases,'threshold_method':'raw per-joint CAN timestamps; >=max(2 position codes, prior1s span+1code), 3 consecutive feedback packets; progressive-reference threshold crossing, NOT fixed motor dead time','progress_warning':'observed-endpoint normalization is descriptive and uses future late hold; never supplied to the online clock','torque_warning':'MIT effort not independently measured motor current','cycle_ms_range':[float(np.diff(t).min()*1000),float(np.diff(t).max()*1000)]}
 last_end=meta['legs'][-1][2];late=(t>=t[-1]-1)
 if t[-1]>last_end+2 and np.ptp(n[t>=last_end],axis=0).max()<1e-10:
  first=(t>=last_end-1)&(t<last_end);result['additional_constant_nominal_hold']={'window_s':[last_end,float(t[-1])],'J4_first_error_deg':float(np.degrees((w-a)[first,3].mean())),'J4_final_error_deg':float(np.degrees((w-a)[late,3].mean())),'J4_actual_change_deg':float(np.degrees(a[late,3].mean()-a[first,3].mean())),'J4_wire_change_deg':float(np.degrees(w[late,3].mean()-w[first,3].mean()))}
 return result

def main():
 result={};hashes={}
 for name,meta in RUNS.items():
  d=load(meta);result[name]=diagnose(d,meta)
  for key in ['csv','can','reference']:p=ROOT/meta[key];hashes[meta[key]]=hashlib.sha256(p.read_bytes()).hexdigest()
 (OUT/'diagnosis.json').write_text(json.dumps(result,indent=2)+'\n');(OUT/'source_hashes.json').write_text(json.dumps(hashes,indent=2)+'\n')
 for name,r in result.items():
  print(name)
  for phase,p in r['phases'].items():
   print(phase, 'Z+',p['positive_Z_peak'],'Z-',p['negative_Z_peak'])
   for j in ['J1','J4','J7']:
    x=p['joints'][j];print(j,{k:round(x[k],4) if isinstance(x[k],float) else x[k] for k in ['nominal_change_deg','actual_delay_from_phase_start_s','actual_delay_from_wire_departure_s','code_velocity_100ms_motion_peak_rad_s','nominal_peak_speed_rad_s','early_hold_wire_minus_actual_deg','late_wire_minus_actual_deg','actual_change_early_to_late_hold_deg','wire_change_early_to_late_hold_deg'] if k in x})
if __name__=='__main__':main()
