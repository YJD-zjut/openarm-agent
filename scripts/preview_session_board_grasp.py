import os
import json,yaml
from pathlib import Path
import cv2,numpy as np
from scipy.spatial.transform import Rotation
from controllers.serial_chain_kinematics import SerialChainKinematics
from planning.grasp_frames import grasp_candidates
p=Path(os.environ.get('OPENARM_GRASP_PREVIEW_DIR','results/gpt_agent_api_review/gpt_6_2_sol/live_dual_retry_1795932517'));geo=json.load(open(p/'current_geometry.json'));face=geo['faces']['d415'];preview=face['optical_preview']
if preview['status']!='optical_preview' or not face['center_inside_support_hull']:raise ValueError('D415 geometry not supported')
m=SerialChainKinematics.from_urdf_file('generated/v10_bimanual_stock_gravity.urdf','right');state=json.load(open(p/'d435.json'));tcp=m.forward(state['joint_state']['position']);hand=np.array(yaml.safe_load(Path('results/EASG-E03/new_handeye_20261127/candidate_hand.yaml').read_text())['calibration']['T_ee_camera']['matrix']);shift=np.eye(4);shift[2,3]=-.067;H=shift@hand;base_local=tcp@H
board_directory=Path('results/gpt_agent_api_review/gpt_6_2_sol/current_dual_board_1795934933');boards=json.load(open(board_directory/'result.json'))['rows'];rows=[]
for i,b in enumerate(boards):
 board_q=json.load(open(board_directory/f'pair_{i}/d435.json'))['joint_state']['position'];B= m.forward(board_q)@H@np.linalg.inv(np.array(b['comparison']['T_d415_d435_current_board']));corners=np.array(preview['corners_camera_m'])@B[:3,:3].T+B[:3,3];top=corners.mean(0);normal=B[:3,:3]@np.array(face['normal_camera']);normal*=1 if normal[2]>0 else -1;approach=-normal;center=top+approach*.025
 y=corners[1]-corners[0];y-=approach*(y@approach);y/=np.linalg.norm(y);R=np.c_[np.cross(y,approach),y,approach]
 response=json.load(open(p/'model_faces.json'))['answer']
 mode=response.get('grasp_mode','undetermined')
 surface={'top_center_base_m':top.tolist(),'normal_base':normal.tolist(),
          'major_axis_base':y.tolist(),'footprint_base_m':corners.tolist(),
          'length_m':.05,'width_m':.05}
 cfg={'object_height_m':.05,'object_dimensions_m':[.05,.05,.05],
      'pregrasp_clearance_above_top_m':.055,'lift_distance_m':.105,
      'approach_axis_tcp':[0,0,1],'closing_axis_tcp':[0,1,0],
      'contact_center':{'translation_tcp_m':[0,0,.0134202646484],'source':'urdf_derived','verified':False}}
 candidates,provenance=grasp_candidates(surface,cfg,tcp,mode)
 local=(corners-base_local[:3,3])@base_local[:3,:3];intr=state['rgbd']['intrinsics'];uv=local[:,:2]/local[:,2,None]*[intr['fx'],intr['fy']]+[intr['ppx'],intr['ppy']]
 rows.append({'historical_board_row':i,'candidate_cube_center_base_m':center.tolist(),'projected_d415_top_in_d435_px':uv.tolist(),'grasp_candidates':candidates})
 if i==0:
  image=cv2.imread(str(p/'d435.jpg'));cv2.polylines(image,[np.rint(uv).astype(np.int32)],True,(0,255,255),2);cv2.putText(image,'D415 plane+top -> D435 (UNVERIFIED chain)',(8,465),cv2.FONT_HERSHEY_SIMPLEX,.46,(0,255,255),1);cv2.imwrite(str(p/'d415_top_projected_d435.jpg'),image)
report={'source':'GPT D415 top selection + same-frame D415 aligned depth; D435 inferred corners rejected for size mismatch','hardware_commands':0,'execution_authorized':False,'geometry_verified':False,'depth_evidence':{k:face[k] for k in ['inliers','inlier_fraction','support_hull_area_fraction','rms_mm','valid_depth_fraction']},'contact_offset_assumed_m':.0134202646484,'rows':rows,'calibration_note':'Historical real hand-eye + current-session common-board observation, used only for diagnostic preview. No absolute physical TCP-contact verification implied.'}
report['historical_board_center_spread_mm']=(np.ptp([x['candidate_cube_center_base_m'] for x in rows],axis=0)*1000).tolist()
(p/'d415_primary_geometry.json').write_text(json.dumps(report,indent=2));print(json.dumps({'center_row0':rows[0]['candidate_cube_center_base_m'],'spread_mm':report['historical_board_center_spread_mm'],'d435_projection':rows[0]['projected_d415_top_in_d435_px']},indent=2))
