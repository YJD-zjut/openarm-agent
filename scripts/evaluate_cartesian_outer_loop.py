#!/usr/bin/env python3
"""Unsmoothed per-run and paired comparison; does not claim external TCP accuracy."""
import argparse,csv,json
from pathlib import Path
import numpy as np
p=argparse.ArgumentParser();p.add_argument('logs',nargs='+',type=Path);p.add_argument('--output',required=True,type=Path);a=p.parse_args();reports=[]
for path in a.logs:
 rows=list(csv.DictReader(path.open()))
 if not rows:raise ValueError('Empty log')
 def col(prefix,n):return np.array([[float(r[f'{prefix}{i}']) for i in range(1,n+1)] for r in rows])
 actual=np.array([[float(r[f'p{axis}_actual']) for axis in 'xyz'] for r in rows]);ref=np.array([[float(r[f'p{axis}_ref']) for axis in 'xyz'] for r in rows]);e=ref-actual;t=np.array([float(r['elapsed_s']) for r in rows]);tail=t>=t[-1]-2
 report={'path':str(path),'mode':rows[0]['mode'],'samples':len(rows),'duration_s':float(t[-1]),'initial_actual_q':col('q_actual',7)[0].tolist(),'initial_reference_q':col('q_ref',7)[0].tolist(),'xyz_rmse_mm':(1000*np.sqrt(np.mean(e**2,axis=0))).tolist(),'max_position_error_mm':float(1000*np.linalg.norm(e,axis=1).max()),'reference_displacement_mm':(1000*(ref[-1]-ref[0])).tolist(),'actual_displacement_mm':(1000*(actual[-1]-actual[0])).tolist(),'return_residual_mm':(1000*(actual[tail].mean(axis=0)-actual[0])).tolist(),'final_hold_error_mm':(1000*e[tail].mean(axis=0)).tolist(),'final_hold_span_mm':(1000*np.ptp(actual[tail],axis=0)).tolist(),'orientation_max_rad':max(float(r['orientation_rad']) for r in rows),'max_abs_correction_rad':float(np.abs(col('correction',7)).max()),'encoder_FK_only':True}
 # Segment results from changes between motion and fixed reference, using raw samples.
 moving=np.r_[False,np.max(np.abs(np.diff(ref,axis=0)),axis=1)>1e-8];bounds=np.r_[0,np.flatnonzero(moving[1:]!=moving[:-1])+1,len(t)]
 report['joint_reference_rmse_rad']=np.sqrt(np.mean((col('q_ref',7)-col('q_actual',7))**2,axis=0)).tolist()
 report['joint_command_rmse_rad']=np.sqrt(np.mean((col('q_cmd',7)-col('q_actual',7))**2,axis=0)).tolist()
 report['max_unintended_z_change_mm']=float(1000*np.abs((actual[:,2]-actual[0,2])-(ref[:,2]-ref[0,2])).max())
 report['segments']=[]
 for lo,hi in zip(bounds[:-1],bounds[1:]):
  if hi-lo<2:continue
  report['segments'].append({'start_s':float(t[lo]),'end_s':float(t[hi-1]),'moving':bool(moving[lo]),'reference_delta_mm':(1000*(ref[hi-1]-ref[lo])).tolist(),'actual_delta_mm':(1000*(actual[hi-1]-actual[lo])).tolist(),'end_error_mm':(1000*e[hi-1]).tolist()})
 report['motion_hold_results']=[]
 for idx,(lo,hi) in enumerate(zip(bounds[:-1],bounds[1:])):
  if not moving[lo] or hi-lo<2:continue
  end=bounds[idx+2] if idx+2<len(bounds) else hi
  goal=ref[hi-1];distance=np.linalg.norm(actual[lo:end]-goal,axis=1);settled=None
  for k in range(len(distance)):
   stop=np.searchsorted(t[lo:end],t[lo+k]+.5)
   if stop<len(distance) and np.all(distance[k:stop+1]<=.002):settled=float(t[lo+k]-t[lo]);break
  report['motion_hold_results'].append({'start_s':float(t[lo]),'hold_end_s':float(t[end-1]),'command_delta_mm':(1000*(goal-ref[max(0,lo-1)])).tolist(),'measured_delta_mm':(1000*(actual[end-1]-actual[max(0,lo-1)])).tolist(),'hold_end_error_mm':(1000*(goal-actual[end-1])).tolist(),'time_to_2mm_for_05s':settled})
 reports.append(report)
comparison={'runs':reports,'matched_initial_positions_within_003rad': all(np.max(np.abs(np.array(r['initial_actual_q'])-reports[0]['initial_actual_q']))<.003 for r in reports),'note':'Initial q check alone does not establish comparability: verify reference hash, MIT gains, FF ownership/scale, load and approach history from passive CAN/raw experiment manifest. Response/repeatability require matched complete repeats.'}
if a.output.exists():raise SystemExit('Output exists')
a.output.write_text(json.dumps(comparison,indent=2)+'\n');print(a.output)
