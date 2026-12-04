"""D415 depth plane + D435 target rays, updating static D415 relation by measured FK.
Stored-data diagnostic only. Never deploys extrinsics or sends motion.
"""
import json,numpy as np,yaml,os
from pathlib import Path
from scipy.spatial.transform import Rotation
from controllers.serial_chain_kinematics import SerialChainKinematics
from planning.prepare_grasp import preview_shared_plane_top
p=Path(os.environ.get('OPENARM_GRASP_PREVIEW_DIR','logs/reference_pregrasp_20261129_rebound/after'));board=Path('results/gpt_agent_api_review/gpt_6_2_sol/current_dual_board_1795934933');g=json.load(open(p/'current_geometry.json'));frames={c:json.load(open(p/f'{c}.json')) for c in ['d415','d435']};response=next(f for f in [p/'model_faces_retry.json',p/'model_faces.json'] if f.exists() and json.load(open(f)).get('answer'));answer=json.load(open(response))['answer'];face=g['faces']['d415']
if 'point_camera_m' not in face:raise ValueError('No D415 plane')
if not face['center_inside_support_hull']:raise ValueError('D415 plane support does not surround center')
m=SerialChainKinematics.from_urdf_file('generated/v10_bimanual_stock_gravity.urdf','right');h=np.array(yaml.safe_load(Path('results/EASG-E03/new_handeye_20261127/candidate_hand.yaml').read_text())['calibration']['T_ee_camera']['matrix']);shift=np.eye(4);shift[2,3]=-.067;H=shift@h;current=m.forward(frames['d435']['joint_state']['position'])@H;rows=[]
for i,b in enumerate(json.load(open(board/'result.json'))['rows']):
 old=json.load(open(board/f'pair_{i}/d435.json'));old_base_camera=m.forward(old['joint_state']['position'])@H;T_old=np.array(b['comparison']['T_d415_d435_current_board']);base_global=old_base_camera@np.linalg.inv(T_old);local_global=np.linalg.inv(current)@base_global
 point=local_global[:3,:3]@np.array(face['point_camera_m'])+local_global[:3,3];normal=local_global[:3,:3]@np.array(face['normal_camera']);poly=np.array(answer['d435']['corners_1000'])*[.639,.479]
 preview=preview_shared_plane_top(poly,frames['d435']['rgbd']['intrinsics'],point,normal,revision=frames['d435']['revision'],corner_evidence=answer['d435']['corner_evidence']);row={'board_pair':i,'preview':preview,'T_d435_d415_updated':local_global.tolist()}
 if 'corners_camera_m' in preview:
  corners=np.array(preview['corners_camera_m'])@current[:3,:3].T+current[:3,3];up=base_global[:3,:3]@np.array(face['normal_camera']);up*=1 if up[2]>0 else -1;row['top_center_base_m']=corners.mean(0).tolist();row['cube_center_base_m']=(corners.mean(0)-up*.025).tolist()
 rows.append(row)
report={'hardware_commands':0,'execution_authorized':False,'geometry_verified':False,'method':'Current measured common-board camera relation -> static D415 base transform -> FK updated D435; D435 model rays intersect D415 fitted plane','d415_plane_evidence':{k:face[k] for k in ['inliers','rms_mm','support_hull_area_fraction','center_inside_support_hull']},'rows':rows,'limitations':['Original hand-eye accuracy remains a dependency of cross-pose transfer','No formal extrinsic overwritten','Saved images not fresh for motion','D415 face/plane and D435 inferred edges retain uncertainty','No physical contact-offset verification implied']};(p/'dual_camera_fused_preview.json').write_text(json.dumps(report,indent=2));print(json.dumps({'d415_plane_evidence':report['d415_plane_evidence'],'rows':[{'board_pair':r['board_pair'],'status':r['preview']['status'],'edges_mm':r['preview'].get('edge_lengths_mm'),'center_base_m':r.get('cube_center_base_m')} for r in rows]},indent=2))
