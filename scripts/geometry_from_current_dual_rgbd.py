"""Read-only dual RGB-D geometry replay; no robot motion clients or publishers."""
import argparse,json
from pathlib import Path
import cv2,numpy as np,yaml
from scipy.spatial.transform import Rotation
from controllers.serial_chain_kinematics import SerialChainKinematics
from planning.prepare_grasp import preview_shared_plane_top


def plane_from_face(depth,meta,polygon):
 intr=meta['intrinsics'];h,w=depth.shape
 mask=cv2.fillConvexPoly(np.zeros((h,w),np.uint8),np.rint(polygon).astype(np.int32),1)
 mask=cv2.erode(mask,np.ones((5,5),np.uint8)).astype(bool)
 yy,xx=np.nonzero(mask&np.isfinite(depth)&(depth>0));rays=np.c_[(xx-intr['ppx'])/intr['fx'],(yy-intr['ppy'])/intr['fy'],np.ones(len(xx))]
 g=meta['depth_from_color'];z=(depth[yy,xx]-g['z_translation_m'])/(rays@np.array(g['z_row']));cloud=rays*z[:,None]
 if len(cloud)<30:raise ValueError('fewer_than_30_valid_depth_points')
 rng=np.random.default_rng(0);sample=cloud[rng.choice(len(cloud),min(6000,len(cloud)),replace=False)]
 best=np.zeros(len(sample),bool)
 for _ in range(128):
  triple=sample[rng.choice(len(sample),3,replace=False)];normal=np.cross(triple[1]-triple[0],triple[2]-triple[0]);norm=np.linalg.norm(normal)
  if norm<1e-10:continue
  normal/=norm;inside=np.abs((sample-triple[0])@normal)<.002
  if inside.sum()>best.sum():best=inside
 center=sample[best].mean(0);normal=np.linalg.svd(sample[best]-center,full_matrices=False)[2][-1];normal*=(-1 if normal@center>0 else 1)
 keep=np.abs((cloud-center)@normal)<.002;center=cloud[keep].mean(0);normal=np.linalg.svd(cloud[keep]-center,full_matrices=False)[2][-1];normal*=(-1 if normal@center>0 else 1)
 support=np.c_[xx[keep],yy[keep]].astype(np.float32);area=cv2.contourArea(cv2.convexHull(support));total=cv2.contourArea(np.asarray(polygon,np.float32))
 centerpx=np.asarray(polygon).mean(0);inside=cv2.pointPolygonTest(cv2.convexHull(support),tuple(map(float,centerpx)),False)>=0
 return {'point_camera_m':center.tolist(),'normal_camera':normal.tolist(),'valid_points':len(cloud),'inliers':int(keep.sum()),'inlier_fraction':float(keep.mean()),'valid_depth_fraction':float(len(cloud)/max(1,mask.sum())),'support_hull_area_fraction':float(area/total),'center_inside_support_hull':bool(inside),'rms_mm':float(np.std((cloud[keep]-center)@normal)*1000)}


def main():
 ap=argparse.ArgumentParser();ap.add_argument('directory',type=Path);a=ap.parse_args();p=a.directory
 responses=[p/'model_faces_retry.json',p/'model_faces.json']
 answer=next((json.loads(f.read_text()).get('answer') for f in responses if f.exists() and json.loads(f.read_text()).get('answer') is not None),None)
 if answer is None:raise ValueError('No successful model target selection')
 frames={k:json.load(open(p/f'{k}.json')) for k in ['d415','d435']};faces={};report={'hardware_commands':0,'execution_authorized':False,'geometry_verified':False,'faces':faces,'source_revisions':{k:v['revision'] for k,v in frames.items()}}
 for camera in ['d415','d435']:
  selected=answer[camera];corners=np.asarray(selected.get('corners_1000'),float)
  if corners.shape!=(4,2) or not np.isfinite(corners).all() or not cv2.isContourConvex(corners.astype(np.float32)):
   faces[camera]={'error':'model_face_unavailable_or_invalid'};continue
  polygon=corners*np.array([.639,.479]);image=cv2.imread(str(p/f'{camera}.jpg'));cv2.polylines(image,[np.rint(polygon).astype(np.int32)],True,(0,255,255),2);cv2.imwrite(str(p/f'{camera}_selected_top.jpg'),image)
  try:
   fit=plane_from_face(np.load(p/f'{camera}_depth.npy'),frames[camera]['rgbd'],polygon);fit['corners_px']=polygon.tolist()
   fit['optical_preview']=preview_shared_plane_top(polygon,frames[camera]['rgbd']['intrinsics'],fit['point_camera_m'],fit['normal_camera'],revision=frames[camera]['revision'],corner_evidence=selected['corner_evidence']);faces[camera]=fit
  except ValueError as e:faces[camera]={'error':str(e),'corners_px':polygon.tolist()}
 if 'point_camera_m' in faces['d415']:
  model=SerialChainKinematics.from_urdf_file('generated/v10_bimanual_stock_gravity.urdf','right');current=model.forward(frames['d435']['joint_state']['position'])
  hand=np.array(yaml.safe_load(Path('results/EASG-E03/new_handeye_20261127/candidate_hand.yaml').read_text())['calibration']['T_ee_camera']['matrix']);shift=np.eye(4);shift[2,3]=-.067;tcp_camera=shift@hand
  board=json.load(open('results/deepseek_prepare_grasp_review/dual_board_current_1795873544/result.json'))['rows'];rows=[]
  f=faces['d415'];point=np.array(f['point_camera_m']);normal=np.array(f['normal_camera'])
  for index,b in enumerate(board):
   base_global=np.array(b['T_base_tcp'])@tcp_camera@np.linalg.inv(np.array(b['T_d415_d435_measured']));base_local=current@tcp_camera;local_global=np.linalg.inv(base_local)@base_global
   local_point=local_global[:3,:3]@point+local_global[:3,3];local_normal=local_global[:3,:3]@normal
   wrist=answer['d435'];poly=np.array(wrist.get('corners_1000'),float)
   if poly.shape!=(4,2):continue
   preview=preview_shared_plane_top(poly*[.639,.479],frames['d435']['rgbd']['intrinsics'],local_point,local_normal,revision=frames['d435']['revision'],corner_evidence=wrist['corner_evidence'])
   row={'historical_board_row':index,'preview':preview}
   if preview.get('status') == 'optical_preview' and 'corners_camera_m' in preview:
    corners=np.array(preview['corners_camera_m'])@base_local[:3,:3].T+base_local[:3,3];top=corners.mean(0);up=base_global[:3,:3]@normal
    if up[2]<0:up=-up
    approach=-up/np.linalg.norm(up);center=top+approach*.025;y=corners[1]-corners[0];y-=approach*(y@approach);y/=np.linalg.norm(y);x=np.cross(y,approach);R=np.c_[x,y,approach]
    rotations=[R@Rotation.from_euler('z',angle,degrees=True).as_matrix() for angle in [0,90,180,270]];R=min(rotations,key=lambda q:np.linalg.norm(Rotation.from_matrix(current[:3,:3].T@q).as_rotvec()))
    poses={}
    for name,height in [('pregrasp',.055),('grasp',0),('lift',.105)]:
     t=np.eye(4);t[:3,:3]=R;t[:3,3]=center+up*height-R@np.array([0,0,.0134202646484]);poses[name]=t.tolist()
    row.update(candidate_cube_center_base_m=center.tolist(),key_tcp_poses=poses,contact_offset_assumed_m=.0134202646484,base_top_normal=up.tolist())
   rows.append(row)
  report['rows']=rows;report['limitations']=['Hand-eye is historical real calibration; current metric grasp verification incomplete','D415/base derived from historical common-board data, not independently verified','13.42 mm contact offset is nominal assumption','No execution authorization or path/collision approval','Separate camera captures are timestamped but not hardware synchronized']
 (p/'current_geometry.json').write_text(json.dumps(report,indent=2));print(json.dumps({'faces':{k:{n:v for n,v in d.items() if n not in ['optical_preview','corners_px']} for k,d in faces.items()},'rows':len(report.get('rows',[]))},indent=2))
if __name__=='__main__':main()
