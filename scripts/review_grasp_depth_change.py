"""Static D415 before/after object-height evidence, read-only saved RGB-D.
No VLM target replacement or motion. Red segmentation is verification-only.
"""
import json,cv2,numpy as np
from pathlib import Path
root=Path('logs/first_grasp_lift_20261129');folders={'before':root/'after_close','after':root/'lift/after'};out={};rng=np.random.default_rng(29)
def points(depth,meta,mask):
 y,x=np.nonzero(mask&np.isfinite(depth)&(depth>0));i=meta['intrinsics'];r=np.c_[(x-i['ppx'])/i['fx'],(y-i['ppy'])/i['fy'],np.ones(len(x))];g=meta['depth_from_color'];z=(depth[y,x]-g['z_translation_m'])/(r@np.array(g['z_row']));return r*z[:,None]
def plane(q,normal_hint=None):
 if len(q)<60:raise ValueError('Insufficient depth')
 sample=q[rng.choice(len(q),min(len(q),5000),replace=False)];best=np.zeros(len(sample),bool)
 for _ in range(256):
  a=sample[rng.choice(len(sample),3,replace=False)];n=np.cross(a[1]-a[0],a[2]-a[0]);length=np.linalg.norm(n)
  if length<1e-10:continue
  n/=length
  if normal_hint is not None and abs(n@normal_hint)<np.cos(np.deg2rad(25)):continue
  keep=abs((sample-a[0])@n)<.002
  if keep.sum()>best.sum():best=keep
 if best.sum()<60:raise ValueError('No supported plane')
 c=sample[best].mean(0);n=np.linalg.svd(sample[best]-c,full_matrices=False)[2][-1];n*=1 if n[2]<0 else -1;return c,n,float(np.std((sample[best]-c)@n)),int(best.sum())
for stage,p in folders.items():
 image=cv2.imread(str(p/'d415.jpg'));depth=np.load(p/'d415_depth.npy');meta=json.load(open(p/'d415.json'))['rgbd'];hsv=cv2.cvtColor(image,cv2.COLOR_BGR2HSV);red=(((hsv[:,:,0]<12)|(hsv[:,:,0]>170))&(hsv[:,:,1]>90)&(hsv[:,:,2]>45)).astype(np.uint8);count,lab,stats,_=cv2.connectedComponentsWithStats(red)
 if count<2:raise ValueError('Red target not observed')
 mask=lab==(1+np.argmax(stats[1:,cv2.CC_STAT_AREA]));mask=cv2.erode(mask.astype(np.uint8),np.ones((3,3),np.uint8)).astype(bool)
 table=np.zeros(mask.shape,bool);table[110:350,100:240]=True;table&=(hsv[:,:,1]<60)&(hsv[:,:,2]>80);tc,tn,noise,support=plane(points(depth,meta,table));obj=points(depth,meta,mask);height=(obj-tc)@tn
 out[stage]={'object_depth_points':len(obj),'object_height_percentiles_mm':(np.percentile(height,[5,50,95])*1000).tolist(),'table_rms_mm':noise*1000,'table_support_points':support,'table_plane_point_camera_m':tc.tolist(),'table_normal_camera':tn.tolist(),'camera_id':'d415','received_unix_ns':meta['received_unix_ns']}
 # Same static camera and fixed before-table plane for paired height comparison.
 if stage=='before':anchor,normal=tc,tn
 out[stage]['height_against_before_table_mm']=(np.percentile((obj-anchor)@normal,[5,50,95])*1000).tolist()
diff=np.array(out['after']['height_against_before_table_mm'])-out['before']['height_against_before_table_mm'];out['height_percentile_changes_mm']=diff.tolist();out['motion_commands']=0;out['full_object_clearance_verified']=False;out['scope']='Visible red-surface depth distribution relative to static D415 table plane. Quantile changes are not tracked material-point displacements; hidden bottom clearance and whole-object lift cannot be certified.';out['robot_fk_lift_mm']=json.load(open(root/'lift/arrival_review.json'))['actual_tcp_delta_base_mm'][2];out['operator_report']='Object only partly lifted; low friction and occlusion. This report is kept separate from automatic evidence.'
(root/'depth_change_review.json').write_text(json.dumps(out,indent=2));print(json.dumps(out,indent=2))
