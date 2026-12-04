"""Read-only audit of stored FK, common-board transform algebra and depth conventions."""
import json,yaml,numpy as np
from pathlib import Path
from scipy.spatial.transform import Rotation
from controllers.serial_chain_kinematics import SerialChainKinematics
p=Path('results/gpt_agent_api_review/gpt_6_2_sol/after_open_refresh_1795934307');m=SerialChainKinematics.from_urdf_file('generated/v10_bimanual_stock_gravity.urdf','right');h=np.array(yaml.safe_load(Path('results/EASG-E03/new_handeye_20261127/candidate_hand.yaml').read_text())['calibration']['T_ee_camera']['matrix']);shift=np.eye(4);shift[2,3]=-.067;H=shift@h
board=json.load(open('results/deepseek_prepare_grasp_review/dual_board_current_1795873544/result.json'))['rows'];rows=[]
for i,b in enumerate(board):
 saved=np.array(b['T_base_tcp']);computed=m.forward(b['joint_state']['position']);C=np.array(b['T_d415_d435_measured']);expected=np.array(b['d415']['T_camera_board'])@np.linalg.inv(np.array(b['d435']['T_camera_board']));G=saved@H@np.linalg.inv(C)
 rows.append({'row':i,'stored_vs_recomputed_fk_translation_mm':float(np.linalg.norm(saved[:3,3]-computed[:3,3])*1000),'stored_vs_recomputed_fk_angle_deg':float(Rotation.from_matrix(saved[:3,:3].T@computed[:3,:3]).magnitude()*180/np.pi),'common_board_transform_matrix_max_difference':float(np.max(np.abs(C-expected))),'closed_chain_board_matrix_max_difference':float(np.max(np.abs(G@np.array(b['d415']['T_camera_board'])-saved@H@np.array(b['d435']['T_camera_board']))))})
r={'hardware_commands':0,'rows':rows,'hand_tcp_conversion':'T_base_tcp @ Trans(0,0,-0.067) @ T_hand_camera','depth_metadata':{},'conclusion':'See numeric residuals; algebra consistency does not validate physical FK/hand-eye accuracy.'}
for c in ['d415','d435']:
 meta=json.load(open(p/f'{c}.json'))['rgbd'];g=meta['depth_from_color'];r['depth_metadata'][c]={'z_row':g['z_row'],'z_translation_mm':g['z_translation_m']*1000,'distortion_coefficients':meta['intrinsics']['coeffs']}
(p/'transform_chain_audit.json').write_text(json.dumps(r,indent=2));print(json.dumps(r,indent=2))
