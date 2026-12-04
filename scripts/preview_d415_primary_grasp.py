import os
import json,yaml
from pathlib import Path
import cv2,numpy as np
from scipy.spatial.transform import Rotation
from controllers.serial_chain_kinematics import SerialChainKinematics
p=Path(os.environ.get('OPENARM_GRASP_PREVIEW_DIR','results/gpt_agent_api_review/gpt_6_2_sol/live_dual_retry_1795932517'));geo=json.load(open(p/'current_geometry.json'));face=geo['faces']['d415'];preview=face['optical_preview']
if preview['status']!='optical_preview' or not face['center_inside_support_hull']:raise ValueError('D415 geometry not supported')
m=SerialChainKinematics.from_urdf_file('generated/v10_bimanual_stock_gravity.urdf','right');state=json.load(open(p/'d435.json'));tcp=m.forward(state['joint_state']['position']);hand=np.array(yaml.safe_load(Path('results/EASG-E03/new_handeye_20261127/candidate_hand.yaml').read_text())['calibration']['T_ee_camera']['matrix']);shift=np.eye(4);shift[2,3]=-.067;H=shift@hand;base_local=tcp@H
boards=json.load(open('results/deepseek_prepare_grasp_review/dual_board_current_1795873544/result.json'))['rows'];rows=[]
for i,b in enumerate(boards):
 B=np.array(b['T_base_tcp'])@H@np.linalg.inv(np.array(b['T_d415_d435_measured']));corners=np.array(preview['corners_camera_m'])@B[:3,:3].T+B[:3,3];top=corners.mean(0);normal=B[:3,:3]@np.array(face['normal_camera']);normal*=1 if normal[2]>0 else -1;approach=-normal;center=top+approach*.025
 y=corners[1]-corners[0];y-=approach*(y@approach);y/=np.linalg.norm(y);R=np.c_[np.cross(y,approach),y,approach]
 candidates=[]
 for angle in [0,90,180,270]:
  rot=R@Rotation.from_euler('z',angle,degrees=True).as_matrix();poses={}
  for name,height in [('pregrasp',.055),('grasp',0),('lift',.105)]:
   t=np.eye(4);t[:3,:3]=rot;t[:3,3]=center+normal*height-rot@np.array([0,0,.0134202646484]);poses[name]=t.tolist()
  candidates.append({'yaw_variant_deg':angle,'key_tcp_poses':poses})
 local=(corners-base_local[:3,3])@base_local[:3,:3];intr=state['rgbd']['intrinsics'];uv=local[:,:2]/local[:,2,None]*[intr['fx'],intr['fy']]+[intr['ppx'],intr['ppy']]
 rows.append({'historical_board_row':i,'candidate_cube_center_base_m':center.tolist(),'projected_d415_top_in_d435_px':uv.tolist(),'grasp_candidates':candidates})
 if i==0:
  image=cv2.imread(str(p/'d435.jpg'));cv2.polylines(image,[np.rint(uv).astype(np.int32)],True,(0,255,255),2);cv2.putText(image,'D415 plane+top -> D435 (UNVERIFIED chain)',(8,465),cv2.FONT_HERSHEY_SIMPLEX,.46,(0,255,255),1);cv2.imwrite(str(p/'d415_top_projected_d435.jpg'),image)
report={'source':'GPT D415 top selection + same-frame D415 aligned depth; D435 inferred corners rejected for size mismatch','hardware_commands':0,'execution_authorized':False,'geometry_verified':False,'depth_evidence':{k:face[k] for k in ['inliers','inlier_fraction','support_hull_area_fraction','rms_mm','valid_depth_fraction']},'contact_offset_assumed_m':.0134202646484,'rows':rows,'calibration_note':'Real historical hand-eye + historical common-board relative-camera observations. No new physical accuracy validation implied.'}
report['historical_board_center_spread_mm']=(np.ptp([x['candidate_cube_center_base_m'] for x in rows],axis=0)*1000).tolist()
(p/'d415_primary_geometry.json').write_text(json.dumps(report,indent=2));print(json.dumps({'center_row0':rows[0]['candidate_cube_center_base_m'],'spread_mm':report['historical_board_center_spread_mm'],'d435_projection':rows[0]['projected_d415_top_in_d435_px']},indent=2))
