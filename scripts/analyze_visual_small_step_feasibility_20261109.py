"""Offline onset, direction/history and endpoint-Jacobian screening; no I/O to robot."""
import json,math
from pathlib import Path
import numpy as np
ROOT=Path(__file__).resolve().parents[1];OUT=ROOT/'results/mit_diagnosis_20261109'

def main():
 c=json.load(open(OUT/'D415_A_independent_motion.json'))['frames'];m=json.load(open(ROOT/'logs/D415_independent_A_20261109_01/metrics.json'))['snapshots'];e=json.load(open(ROOT/'logs/D415_independent_A_20261109_01/execution.json'));events=e['events'];ev={x['phase']:x['t'] for x in events};mt=np.array([x['t'] for x in m]);ref=np.array([x['command_model_xyz_m'] for x in m])*1000;ct=np.array([x['host_monotonic'] for x in c]);means={}
 phases=['initial_hold','x_out_hold','x_back_hold','y_out_hold','y_back_hold']
 for phase in phases:
  i=next(i for i,x in enumerate(events) if x['phase']==phase);end=events[i+1]['t'] if i+1<len(events) else events[0]['t']+92
  a=[x for x in c if end-2<=x['host_monotonic']<end];means[phase]={k:np.median([x[k] for x in a],axis=0) for k in ['centroid_camera_delta_mm','jaw_patch_midpoint_camera_delta_mm','mean_pixel_delta']};means[phase]['frame_count']=len(a)
 def ref_at(t):return np.array([np.interp(t,mt,ref[:,j]) for j in range(3)])
 strokes=[];phase_data={}
 for phase,pre,axis,sign in [('x_out','initial_hold',0,1),('x_back','x_out_hold',0,-1),('y_out','x_back_hold',1,1),('y_back','y_out_hold',1,-1)]:
  t0=ev[phase];t1=ev[phase+'_hold'];a=[x for x in c if t0<=x['host_monotonic']<t1];prev=[x for x in m if t0-2<=x['t']<t0];ref0=np.median([x['command_model_xyz_m'] for x in prev],axis=0)*1000
  u=np.array([(ref_at(x['host_monotonic'])[axis]-ref0[axis])*sign for x in a]);q=np.array([x['centroid_camera_delta_mm'] for x in a]);jaw=np.array([x['jaw_patch_midpoint_camera_delta_mm'] for x in a]);y=q-means[pre]['centroid_camera_delta_mm'];yj=jaw-means[pre]['jaw_patch_midpoint_camera_delta_mm'];end=means[phase+'_hold']['centroid_camera_delta_mm']-means[pre]['centroid_camera_delta_mm'];endj=means[phase+'_hold']['jaw_patch_midpoint_camera_delta_mm']-means[pre]['jaw_patch_midpoint_camera_delta_mm'];progress=y@end/(np.linalg.norm(end)**2)*20
  item={'phase':phase,'frames':len(a),'reference_motion_duration_sec':t1-t0,'end_centroid_3D_delta_mm':end.tolist(),'end_jaw_proxy_3D_delta_mm':endj.tolist(),'onset_sensitivity':[]}
  for field,values,thresholds in [('rigid_centroid',y,[.5,1.,2.]),('jaw_proxy',yj,[1.,1.5,2.])]:
   for threshold in thresholds:
    idx=None
    for k in range(len(a)-2):
     if all(np.linalg.norm(v)>=threshold for v in values[k:k+3]) and a[k+2]['host_monotonic']-a[k]['host_monotonic']<=.35:idx=k;break
    result={'field':field,'threshold_mm':threshold,'sustained_samples':3,'sustained_window_max_sec':.35,'first_response_latency_sec':None,'command_progress_at_onset_mm':None}
    if idx is not None:
     stamp=a[idx]['host_monotonic'];n=np.searchsorted(mt,stamp,side='right')-1;s=m[n];err=np.array(s['command_rad'])-s['actual_rad'];P=np.array(s['kp'])*err
     result.update(first_response_latency_sec=stamp-t0,command_progress_at_onset_mm=float(u[idx]),nearest_prior_CAN_snapshot_age_sec=stamp-mt[n],joint_error_at_onset_rad=err.tolist(),P_sdk_at_onset=P.tolist(),effort_sdk_at_onset=s['reported_effort_sdk'])
    item['onset_sensitivity'].append(result)
  predicted=u[:,None]*end/20;item['endpoint_linear_model_motion_RMSE_mm']=float(np.sqrt(np.mean(np.sum((y-predicted)**2,axis=1))));item['endpoint_linear_model_max_deviation_mm']=float(max(np.linalg.norm(y-predicted,axis=1)))
  item['sample_at_command_mm']=[]
  for level in [1,2,3,5,8,10,12,15,18]:
   k=int(np.argmin(abs(u-level)));item['sample_at_command_mm'].append({'requested_level_mm':level,'actual_reference_progress_mm':float(u[k]),'elapsed_sec':a[k]['host_monotonic']-t0,'centroid_displacement_norm_mm':float(np.linalg.norm(y[k])),'jaw_proxy_displacement_norm_mm':float(np.linalg.norm(yj[k])),'equivalent_endpoint_linear_command_mm':float(progress[k])})
  strokes.append(item);phase_data[phase]={'t':np.array([x['host_monotonic']-t0 for x in a]),'u':u,'absolute_ref':u if sign>0 else 20-u,'q_global':q,'proxy_global':jaw,'y':y,'yj':yj}
 pairs=[]
 for axis in ['x','y']:
  f,b=phase_data[axis+'_out'],phase_data[axis+'_back']
  for level in [2,5,10,15,18]:
   i=int(np.argmin(abs(f['absolute_ref']-level)));j=int(np.argmin(abs(b['absolute_ref']-level)))
   pairs.append({'axis':axis,'command_coordinate_mm':level,'forward_actual_reference_mm':float(f['absolute_ref'][i]),'return_actual_reference_mm':float(b['absolute_ref'][j]),'reference_mismatch_mm':float(abs(f['absolute_ref'][i]-b['absolute_ref'][j])),'centroid_direction_gap_norm_mm':float(np.linalg.norm(f['q_global'][i]-b['q_global'][j])),'jaw_proxy_direction_gap_norm_mm':float(np.linalg.norm(f['proxy_global'][i]-b['proxy_global'][j]))})
 J=np.column_stack([(means['x_out_hold']['mean_pixel_delta']-means['initial_hold']['mean_pixel_delta'])/20,(means['y_out_hold']['mean_pixel_delta']-means['x_back_hold']['mean_pixel_delta'])/20]);inverse=np.linalg.inv(J);examples=[]
 for error in [[1,0],[0,1],[2,2],[5,5]]:
  u=inverse@np.array(error);examples.append({'desired_image_change_px':error,'linear_inverse_command_mm':u.tolist(),'command_norm_mm':float(np.linalg.norm(u)),'deployment_allowed':False})
 report={'offline_only':True,'robot_commands_sent':False,'new_motion_trials':0,'stroke_results':strokes,'same_reference_direction_pairs':pairs,'endpoint_pixel_response_matrix_px_per_command_mm':J.tolist(),'pixel_matrix_condition':float(np.linalg.cond(J)),'inverse_examples_offline_only':examples,'independent_cycles':1,'minimum_step_settle_response_identified':False,'small_step_visual_servo_ready':False,'limitations':['Onset thresholds are offline sensitivity definitions, not new robot safety gates.','Different camera surface observation points and calibrated TCP not interchangeable.','Static noise floor around0.5mm centroid/1.5mm proxy; sub-noise samples cannot establish no motion.','Continuous ramp samples are not independent isolated step-and-hold trials.','One cycle cannot establish repeatability or local inverse convergence; endpoint-only matrix not deployable.','Trajectory start reference preload and direction change the response.']}
 with (OUT/'small_step_feasibility.json').open('x') as f:json.dump(report,f,indent=2)
 import matplotlib
 matplotlib.use('Agg')
 import matplotlib.pyplot as plt
 fig,axs=plt.subplots(2,2,figsize=(12,8))
 for ax,stroke in zip(axs.flat,strokes):
  x=phase_data[stroke['phase']];ax.plot(x['u'],np.linalg.norm(x['y'],axis=1),label='Rigid centroid');ax.plot(x['u'],np.linalg.norm(x['yj'],axis=1),label='Jaw proxy',alpha=.8);end=np.linalg.norm(stroke['end_centroid_3D_delta_mm']);ax.plot([0,20],[0,end],'--',label='Endpoint linear prediction');ax.set(title=stroke['phase'],xlabel='Signed command progress magnitude (mm)',ylabel='Observed point displacement norm (mm)');ax.grid(alpha=.2);ax.legend(fontsize=8)
 fig.suptitle('Existing fixed-A continuous ramps: endpoint gain does not establish small-step response');fig.tight_layout();fig.savefig(OUT/'small_step_response_curves.png',dpi=160);plt.close(fig)
 print('Pixel matrix',J.tolist(),'condition',np.linalg.cond(J))
 for s in strokes:
  print(s['phase'],'centroid1mm',[(x['first_response_latency_sec'],x['command_progress_at_onset_mm']) for x in s['onset_sensitivity'] if x['field']=='rigid_centroid' and x['threshold_mm']==1.],'linearRMSE',s['endpoint_linear_model_motion_RMSE_mm'])
 print('Direction pairs',pairs)

if __name__=='__main__':main()
