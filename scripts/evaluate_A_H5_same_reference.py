"""Offline matched-reference comparison: raw codes, seven-joint holds, camera features."""
import json,sys
from pathlib import Path
import numpy as np
ROOT=Path(__file__).resolve().parents[1];OUT=ROOT/'results/mit_diagnosis_20261109/A_H5_round'

def main():
 e=json.load(open(ROOT/'logs/A_H5_D415_20261109_01/execution.json'));m=json.load(open(ROOT/'logs/A_H5_D415_20261109_01/metrics.json'));cam=json.load(open(OUT/'independent_motion.json'));plan=json.load(open(OUT/'execution_plan_camera_bound.json'));assert e['completed'];events=e['events'];ends={x['phase']:events[i+1]['t'] if i+1<len(events) else events[0]['t']+120 for i,x in enumerate(events)};phases=['y5_forward_hold','y5_return_hold'];rows={};camera={};summaries={}
 for phase in phases:
  s=[x for x in m['snapshots'] if x['phase']==phase];end=s[-1]['t'];late=[x for x in s if x['t']>=end-2];early=[x for x in s if x['t']<=s[0]['t']+2];tail=[x for x in s if x['t']>=end-10];q=np.array([x['actual_rad'] for x in late]);ref=np.array([x['command_rad'] for x in late]);sp=np.ptp([x['actual_rad'] for x in tail],axis=0);rows[phase]=late
  assert max(np.ptp(ref,axis=0))==0 and max(sp)<.003
  summaries[phase]={'reference_rad':ref.mean(axis=0).tolist(),'actual_rad':q.mean(axis=0).tolist(),'error_rad':(ref-q).mean(axis=0).tolist(),'last10s_actual_span_rad':sp.tolist(),'early_actual_rad':np.mean([x['actual_rad'] for x in early],axis=0).tolist(),'late_minus_early_actual_rad':(q.mean(axis=0)-np.mean([x['actual_rad'] for x in early],axis=0)).tolist(),'last10s_duration_sec':tail[-1]['t']-tail[0]['t'],'effort_mean_sdk':np.mean([x['reported_effort_sdk'] for x in late],axis=0).tolist(),'FF_mean_sdk':np.mean([x['feedforward_sdk'] for x in late],axis=0).tolist(),'model_TCP_mean_m':np.mean([x['actual_model_xyz_m'] for x in late],axis=0).tolist()}
  camera[phase]=[x for x in cam['frames'] if ends[phase]-2<=x['host_monotonic']<ends[phase] and x['valid']];assert len(camera[phase])>=15
 # Force common feature identities across both late windows; avoid lost-track composition bias.
 ids=set(camera[phases[0]][0]['active_feature_indices'])
 for phase in phases:
  for row in camera[phase]:ids &=set(row['active_feature_indices'])
 ids=sorted(ids);assert len(ids)>=20
 refpixels=np.array(cam['reference_features_px'])[ids]
 for phase in phases:
  pixels=[]
  for row in camera[phase]:
   index={j:i for i,j in enumerate(row['active_feature_indices'])};pts=np.array(row['tracked_pixels'])[[index[j] for j in ids]];pixels.append((pts-refpixels).mean(axis=0))
  pixels=np.array(pixels);v=np.array([x['centroid_camera_delta_mm'] for x in camera[phase]])
  summaries[phase]['camera']={'common_features':len(ids),'frames':len(pixels),'mean_pixel_delta':np.median(pixels,axis=0).tolist(),'pixel_span_px':np.ptp(pixels,axis=0).tolist(),'pixel_std_px':pixels.std(axis=0).tolist(),'rigid_centroid_camera_delta_mm':np.median(v,axis=0).tolist(),'rigid_centroid_span_mm':np.ptp(v,axis=0).tolist()}
 # Audit actual wire holds, not only the requested target or ROS reference.
 codes={phase:{j:set() for j in range(1,8)} for phase in phases};gains={phase:{j:set() for j in range(1,8)} for phase in phases}
 for line in (ROOT/'logs/A_H5_D415_20261109_01/raw_can.jsonl').open():
  x=json.loads(line)
  if x['phase'] in codes and 1<=x['id']<=7:
   d=bytes.fromhex(x['data']);j=x['id'];codes[x['phase']][j].add(int.from_bytes(d[:2],'big'));gains[x['phase']][j].add(((d[3]&15)*256+d[4],d[5]*16+(d[6]>>4),d[2]*16+(d[3]>>4)))
 for phase in phases:
  observed=[]
  for j in range(1,8):
   assert len(codes[phase][j])==1;observed.append(next(iter(codes[phase][j])));assert gains[phase][j]=={([540,540,495,475,108,163,108][j-1],[2293,2129,1638,1474,655,573,491][j-1],2047)}
  assert observed==plan['paired_hold_codes'][phase];summaries[phase]['wire_reference_codes']=observed
 f,b=[summaries[p] for p in phases];dq=np.array(b['actual_rad'])-f['actual_rad'];dp=np.array(b['camera']['mean_pixel_delta'])-f['camera']['mean_pixel_delta'];dv=np.array(b['camera']['rigid_centroid_camera_delta_mm'])-f['camera']['rigid_centroid_camera_delta_mm'];dtcp=(np.array(b['model_TCP_mean_m'])-f['model_TCP_mean_m'])*1000
 report={'offline_only':True,'one_cycle_completed':True,'same7wire_reference_confirmed':True,'same_gains_zero_velocity_confirmed':True,'holds':summaries,'return_minus_forward_actual_rad':dq.tolist(),'return_minus_forward_actual_deg':np.degrees(dq).tolist(),'return_minus_forward_common_feature_pixels':dp.tolist(),'pixel_difference_norm':float(np.linalg.norm(dp)),'rigid_centroid_difference_camera_mm':dv.tolist(),'rigid_centroid_difference_norm_mm':float(np.linalg.norm(dv)),'encoder_model_TCP_difference_mm':dtcp.tolist(),'exact_physical_TCP_or_baseZ_measurement':False,'direct_jaw_depth_used_for_decision':False,'new_motion_executed_by_analysis':False}
 with (OUT/'same_reference_comparison.json').open('x') as h:json.dump(report,h,indent=2)
 print(json.dumps({k:v for k,v in report.items() if k!='holds'},indent=2))
 for phase,h in summaries.items():print(phase,'last10span',h['last10s_actual_span_rad'],'late-early',h['late_minus_early_actual_rad'],'camera',h['camera'])

if __name__=='__main__':main()
