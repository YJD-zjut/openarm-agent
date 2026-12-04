import json,yaml,numpy as np,cv2
from pathlib import Path
from scipy.spatial.transform import Rotation
from controllers.serial_chain_kinematics import SerialChainKinematics
p=Path('results/gpt_agent_api_review/gpt_6_2_sol/after_open_refresh_1795934307');g=json.load(open(p/'current_geometry.json'));frames={c:json.load(open(p/f'{c}.json')) for c in ['d415','d435']};m=SerialChainKinematics.from_urdf_file('generated/v10_bimanual_stock_gravity.urdf','right');h=np.array(yaml.safe_load(Path('results/EASG-E03/new_handeye_20261127/candidate_hand.yaml').read_text())['calibration']['T_ee_camera']['matrix']);shift=np.eye(4);shift[2,3]=-.067;H=shift@h;L=m.forward(frames['d435']['joint_state']['position'])@H
boards=json.load(open('results/deepseek_prepare_grasp_review/dual_board_current_1795873544/result.json'))['rows'];out={'hardware_commands':0,'rows':[]}
def project(x,c):
 i=frames[c]['rgbd']['intrinsics'];return x[:,:2]/x[:,2,None]*[i['fx'],i['fy']]+[i['ppx'],i['ppy']]
for idx,b in enumerate(boards):
 G=np.array(b['T_base_tcp'])@H@np.linalg.inv(np.array(b['T_d415_d435_measured']));T=np.linalg.inv(L)@G
 faces={c:np.array(g['faces'][c]['optical_preview']['corners_camera_m']) for c in frames};global_in_local=faces['d415']@T[:3,:3].T+T[:3,3]
 local_in_global=(faces['d435']-T[:3,3])@T[:3,:3];a=project(global_in_local,'d435');bb=project(local_in_global,'d415')
 n=np.array(g['faces']['d435']['normal_camera']);v=(global_in_local-np.array(g['faces']['d435']['point_camera_m']))@n
 normal=T[:3,:3]@np.array(g['faces']['d415']['normal_camera']);angle=np.degrees(np.arccos(np.clip(abs(normal@n),0,1)))
 out['rows'].append({'historical_board_row':idx,'d415_corners_distance_to_d435_plane_mm':(v*1000).tolist(),'normal_angle_deg':float(angle),'d415_top_projected_d435_px':a.tolist(),'d435_top_projected_d415_px':bb.tolist(),'centroid_reprojection_difference_d435_px':(a.mean(0)-np.array(g['faces']['d435']['corners_px']).mean(0)).tolist()})
 if idx==0:
  for c,other in [('d435',a),('d415',bb)]:
   im=cv2.imread(str(p/f'{c}.jpg'));own=np.array(g['faces'][c]['corners_px']);cv2.polylines(im,[np.rint(own).astype(np.int32)],True,(0,255,255),2);cv2.polylines(im,[np.rint(other).astype(np.int32)],True,(255,0,255),2);cv2.putText(im,'Yellow: own estimate; magenta: other camera',(6,460),cv2.FONT_HERSHEY_SIMPLEX,.45,(255,255,255),1);cv2.imwrite(str(p/f'{c}_cross_projection.jpg'),im)
out['timestamp_diagnostics']={c:{'color_depth_skew_ms':frames[c]['rgbd']['color_timestamp_ms']-frames[c]['rgbd']['depth_timestamp_ms'],'rgb_joint_skew_ms':frames[c]['rgbd']['color_timestamp_ms']-frames[c]['joint_state']['stamp_ns']/1e6} for c in frames};out['cross_camera_color_skew_ms']=frames['d415']['rgbd']['color_timestamp_ms']-frames['d435']['rgbd']['color_timestamp_ms'];(p/'cross_projection_audit.json').write_text(json.dumps(out,indent=2));print(json.dumps(out,indent=2))
