"""Replay unchanged cube selections with newly measured shared-board geometry.
Diagnostic only: no calibration deployment, ROS publishers or movement commands.
"""
import json,numpy as np,cv2
from pathlib import Path
from scipy.spatial.transform import Rotation
cube=Path('results/gpt_agent_api_review/gpt_6_2_sol/after_open_refresh_1795934307')
board=Path('results/gpt_agent_api_review/gpt_6_2_sol/current_dual_board_1795934933')
g=json.load(open(cube/'current_geometry.json'));frames={c:json.load(open(cube/f'{c}.json')) for c in ['d415','d435']};rows=json.load(open(board/'result.json'))['rows'];out={'hardware_commands':0,'formal_extrinsic_changed':False,'gpt_selection_changed':False,'rows':[]}
def project(points,c):
 i=frames[c]['rgbd']['intrinsics'];return points[:,:2]/points[:,2,None]*[i['fx'],i['fy']]+[i['ppx'],i['ppy']]
for idx,row in enumerate(rows):
 T=np.array(row['comparison']['T_d415_d435_current_board']);inv=np.linalg.inv(T)
 a=np.array(g['faces']['d415']['optical_preview']['corners_camera_m']);b=np.array(g['faces']['d435']['optical_preview']['corners_camera_m']);a_local=a@inv[:3,:3].T+inv[:3,3];b_global=b@T[:3,:3].T+T[:3,3]
 n=np.array(g['faces']['d435']['normal_camera']);ng=inv[:3,:3]@np.array(g['faces']['d415']['normal_camera']);diff=a_local.mean(0)-b.mean(0)
 o={'board_pair':idx,'top_center_disagreement_mm':float(np.linalg.norm(diff)*1000),'d415_minus_d435_in_d435_mm':(diff*1000).tolist(),'d415_corners_distance_to_d435_plane_mm':(((a_local-np.array(g['faces']['d435']['point_camera_m']))@n)*1000).tolist(),'normal_angle_deg':float(np.degrees(np.arccos(np.clip(abs(ng@n),0,1)))),'centroid_reprojection_difference_d435_px':(project(a_local,'d435').mean(0)-np.array(g['faces']['d435']['corners_px']).mean(0)).tolist()};out['rows'].append(o)
 if idx==0:
  for c,other in [('d435',project(a_local,'d435')),('d415',project(b_global,'d415'))]:
   im=cv2.imread(str(cube/f'{c}.jpg'));cv2.polylines(im,[np.rint(g['faces'][c]['corners_px']).astype(np.int32)],True,(0,255,255),2);cv2.polylines(im,[np.rint(other).astype(np.int32)],True,(255,0,255),2);cv2.putText(im,'Yellow: original GPT; magenta: current board transfer',(5,462),cv2.FONT_HERSHEY_SIMPLEX,.39,(255,255,255),1);cv2.imwrite(str(board/f'{c}_current_transfer.jpg'),im)
out['limitations']=['Current common-board transform is a session diagnostic, not a verified replacement of hand-eye','Cube and board captured at different times; stationary wrist/FK check required','PnP depends on actual printed board dimensions/flatness','Residual depth and target-corner uncertainty remain; no physical TCP-contact calibration']
(board/'unchanged_gpt_transfer_review.json').write_text(json.dumps(out,indent=2));print(json.dumps(out,indent=2))
