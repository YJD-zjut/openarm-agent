"""Saved full RGB-D lift evidence, fixed-camera depth analysis, one Agent call.
No robot/CAN/ROS clients or command dispatch. Raw depth stays archived unchanged.
"""
import argparse,hashlib,json,sys,csv
from pathlib import Path
import cv2,numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'external/openarm_agent'))
from openarm_agent.vlm import GPTBackend
sys.path.insert(0,str(ROOT/'integrations/codex_openarm_mcp/offline'))
from baseline_rgbd_math import cloud,plane,red_mask,percent





def main():
 ap=argparse.ArgumentParser();ap.add_argument('--session',type=Path,required=True);ap.add_argument('--lift',type=Path,required=True);ap.add_argument('--output',type=Path,required=True);a=ap.parse_args();a.output.mkdir(exist_ok=False)
 folders={'before':a.session/'after_completed_closure','after':a.session/'after_lift_30mm'};frames={};e={'scope':'Saved observations of the completed one-time lift; no new motion','hardware_commands':0,'depth_deprojection':'Aligned depth values retain originating depth-camera Z; corrected using depth_from_color z_row and translation, then deprojected with color intrinsics.','raw_file_sha256':{},'observations':{}}
 rgb_paths=[]
 for camera in ['d415','d435']:
  for stage,p in folders.items():
   meta=json.load(open(p/f'{camera}.json'));depth=np.load(p/f'{camera}_depth.npy');im=cv2.imread(str(p/f'{camera}.jpg'));mask=red_mask(im);q,uv=cloud(depth,meta['rgbd'],mask)
   row={'revision':meta['revision'],'image_metadata':meta['image'],'rgbd':meta['rgbd'],'joint_state':meta['joint_state'],'red_mask_pixels':int(mask.sum()),'red_valid_depth_points':len(q),'red_valid_depth_fraction':float(len(q)/max(1,mask.sum())),'red_camera_xyz_percentiles_m':percent(q),'red_pixel_bbox':cv2.boundingRect(mask.astype(np.uint8)),'red_camera_point_samples_m':q[np.linspace(0,len(q)-1,min(32,len(q)),dtype=int)].tolist() if len(q) else []}
   for file in [p/f'{camera}.json',p/f'{camera}.jpg',p/f'{camera}_depth.npy']:e['raw_file_sha256'][str(file)]=hashlib.sha256(file.read_bytes()).hexdigest()
   frames[(camera,stage)]={'meta':meta,'depth':depth,'im':im,'red':mask,'points':q};e['observations'][f'{camera}_{stage}']=row;rgb_paths.append(p/f'{camera}.jpg')
 # D415 is fixed. Estimate table independently per image, compare against ONE before plane.
 fixed={}
 for stage in ['before','after']:
  f=frames[('d415',stage)];hsv=cv2.cvtColor(f['im'],cv2.COLOR_BGR2HSV);mask=np.zeros(f['red'].shape,bool);mask[130:350,100:240]=True;mask&=(hsv[:,:,1]<60)&(hsv[:,:,2]>80)
  points,_=cloud(f['depth'],f['meta']['rgbd'],mask);c,n,quality=plane(points)
  if stage=='before':c0,n0=c,n
  heights=(f['points']-c0)@n0;fixed[stage]={'table_point_camera_m':c.tolist(),'table_normal_camera':n.tolist(),'table_fit':quality,'table_median_residual_against_before_plane_mm':float(np.median((points-c0)@n0)*1000),'visible_red_surface_height_above_before_table_percentiles_mm':percent(heights*1000)}
 e['fixed_D415_depth']=fixed
 hb=fixed['before']['visible_red_surface_height_above_before_table_percentiles_mm'];ha=fixed['after']['visible_red_surface_height_above_before_table_percentiles_mm'];e['visible_red_surface_height_percentile_changes_mm']=(np.array(ha)-hb).tolist() if hb and ha else None
 # Track corresponding image points on red region; report availability and residuals without treating distribution centroids as material points.
 before=frames[('d415','before')];after=frames[('d415','after')];gray0=cv2.cvtColor(before['im'],cv2.COLOR_BGR2GRAY);gray1=cv2.cvtColor(after['im'],cv2.COLOR_BGR2GRAY)
 points=cv2.goodFeaturesToTrack(gray0,150,.01,3,mask=before['red'].astype(np.uint8)*255);track={'candidate_features':0 if points is None else len(points),'limitations':'Red-region sparse optical-flow checks can include depth edge noise; not certified rigid-body registration.'}
 if points is not None:
  dest,status,err=cv2.calcOpticalFlowPyrLK(gray0,gray1,points,None,winSize=(21,21),maxLevel=3);back,bst,_=cv2.calcOpticalFlowPyrLK(gray1,gray0,dest,None,winSize=(21,21),maxLevel=3);rows=[]
  for p0,p1,pback,ok,okback in zip(points.reshape(-1,2),dest.reshape(-1,2),back.reshape(-1,2),status.ravel(),bst.ravel()):
   if not ok or not okback:continue
   x0,y0=np.rint(p0).astype(int);x1,y1=np.rint(p1).astype(int)
   if not (0<=x1<640 and 0<=y1<480) or not after['red'][y1,x1]:continue
   fb=float(np.linalg.norm(pback-p0))
   row={'before_uv':p0.tolist(),'after_uv':p1.tolist(),'pixel_delta':(p1-p0).tolist(),'forward_backward_error_px':fb}
   xyz=[]
   for f,x,y in [(before,x0,y0),(after,x1,y1)]:
    valid=np.zeros(f['red'].shape,bool);valid[y,x]=True;q,_=cloud(f['depth'],f['meta']['rgbd'],valid);xyz.append(q[0] if len(q) else None)
   if all(q is not None for q in xyz):row['camera_delta_mm']=((xyz[1]-xyz[0])*1000).tolist();row['height_delta_against_table_mm']=float((xyz[1]-xyz[0])@n0*1000)
   rows.append(row)
  track['tracks']=rows
 e['D415_red_feature_tracks']=track
 e['robot_motion_summary']=json.load(open(a.lift/'lift_motion_summary.json'));e['executor_result']=json.load(open(a.lift/'lift_result.json'))
 e['closure_result']=json.load(open(ROOT/'logs/agent_closure_20261130_user_continuation/outcome.json'))
 e['gripper_before_m']=json.load(open(folders['before']/'evidence.json'))['finger_joint_m'];e['gripper_after_m']=json.load(open(folders['after']/'evidence.json'))['finger_joint_m']
 with (a.lift/'motion.csv').open() as f:motion=list(csv.DictReader(f))
 sample_indices=np.unique(np.r_[np.arange(0,len(motion),max(1,len(motion)//16)),len(motion)-1]);e['arm_trajectory_samples']=[{k:r[k] for k in ['elapsed_s','px_actual','py_actual','pz_actual','orientation_rad',*[f'q_actual{i}' for i in []]] if k in r} for r in [motion[i] for i in sample_indices]]
 e['limitations']=['Only one saved before and after RGB-D pair; no repeated-frame noise or sustained-retention estimate.','Red mask is color-based visible-surface segmentation; cannot identify hidden cube bottom. Height distribution changes are NOT corresponding material-point displacement.','Table fit RMS is not a bound on target depth bias or calibration error. Camera stability cross-check uses table residuals, not full independent calibration.','D435 moves with the wrist. Raw wrist depth differences cannot establish world lift; treat as relative pad/target evidence.','Finger feedback is one mirrored slide coordinate, not total jaw gap. Effort 3 is requested action value, not measured regulated grip force.','Robot FK rise is arm-motion evidence, not independent object lift. Nominal cube/contact geometry is a prior, not proof of full clearance.']
 # Four scientific depth panels, shared color scale per camera; grey = invalid.
 fig,axes=plt.subplots(2,2,figsize=(12,9));cm=plt.get_cmap('viridis').copy();cm.set_bad('lightgrey')
 for ci,camera in enumerate(['d415','d435']):
  valid=np.concatenate([frames[(camera,s)]['depth'][frames[(camera,s)]['depth']>0] for s in ['before','after']]);lo,hi=np.percentile(valid,[1,95])
  for si,stage in enumerate(['before','after']):
   dep=frames[(camera,stage)]['depth'];im=axes[ci,si].imshow(np.ma.masked_where(dep<=0,dep),cmap=cm,vmin=lo,vmax=hi);axes[ci,si].set_title(f'{camera} {stage}: depth (m); grey invalid');fig.colorbar(im,ax=axes[ci,si],fraction=.046)
 fig.tight_layout();fig.savefig(a.output/'depth_maps.png',dpi=110);plt.close(fig)
 (a.output/'evidence.json').write_text(json.dumps(e,indent=2,ensure_ascii=False))
 print(json.dumps({'fixed_depth':fixed,'height_percentile_changes_mm':e['visible_red_surface_height_percentile_changes_mm'],'tracked_features':track.get('candidate_features'),'valid_tracks':len(track.get('tracks',[]))},indent=2),flush=True)
 prompt='''You are the OpenArm manipulation Agent. Reassess the completed grasp-and-lift using ALL supplied RGB-D evidence, not just RGB or robot arrival. Images 1/2 are fixed D415 before/after, images3/4 moving wrist D435 before/after, image5 is a scientific depth-map montage (grey invalid; meters; shared scale per camera). Supplied numeric analysis deprojects raw aligned depth with proper depth-Z correction, fits a fixed-camera table plane, describes visible red-surface height before/after, camera stability and corresponding red feature tracks where available. Inspect validity counts and uncertainties. Some surfaces are hidden; quantile change is not a corresponding point displacement. Distinguish evidence that a visible surface rose, that the cube moved with jaws, and that the WHOLE cube bottom cleared the table. If depth supports an inference even where RGB is occluded, use it with assumptions stated. Do not require an RGB-visible gap if geometry/depth independently support clearance, and do not infer exact hidden-bottom height from FK alone. No operator success verdict is provided. Raw depth arrays are archived; you receive derived full-resolution analyses, sampled point coordinates, metadata and depth-map images, not the literal .npy binary. Do not invent missing samples. No movement requested. Return JSON {"object_between_fingers":true/false/null,"object_moved_with_gripper":true/false/null,"object_lifted":true/false/null,"whole_object_clear_of_table":true/false/null,"rgb_visible_table_gap":true/false/null,"result":"grasp_confirmed"/"grasp_failed"/"lift_candidate"/"uncertain","evidence_used":[],"remaining_uncertainties":[],"difference_from_rgb_only_judgment":string,"next_skill":"verify"/"observe_global"/"observe_local"/"stop","reason":string}. EVIDENCE: '''+json.dumps(e,ensure_ascii=False)
 (a.output/'prompt.txt').write_text(prompt);b=GPTBackend();answer,_=b.complete(prompt,images=[p.read_bytes() for p in rgb_paths]+[(a.output/'depth_maps.png').read_bytes()],max_tokens=2000)
 (a.output/'agent_decision.json').write_text(json.dumps({'answer':answer,'call':b.last_call,'hardware_commands':0},ensure_ascii=False,indent=2));print(json.dumps(answer,ensure_ascii=False,indent=2))
if __name__=='__main__':main()
