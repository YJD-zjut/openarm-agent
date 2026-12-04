import os
import json
from pathlib import Path
import numpy as np
from scipy.optimize import minimize
from scipy.spatial.transform import Rotation
from controllers.serial_chain_kinematics import SerialChainKinematics
p=Path(os.environ.get('OPENARM_GRASP_PREVIEW_DIR','results/gpt_agent_api_review/gpt_6_2_sol/live_dual_retry_1795932517'));r=json.load(open(p/'d415_primary_geometry.json'));row=r['rows'][0];m=SerialChainKinematics.from_urdf_file('generated/v10_bimanual_stock_gravity.urdf','right')
old=json.load(open('results/gpt_agent_api_review/gpt_6_2_sol/completion_depth_1795929130/original_handeye_recomputed/contact_preserving_geometry.json'));seed=old['q_rad'];oldrot=np.array(old['key_poses']['grasp']['tcp_matrix'])[:3,:3];candidate=min(row['grasp_candidates'],key=lambda x:Rotation.from_matrix(oldrot.T@np.array(x['key_tcp_poses']['grasp'])[:3,:3]).magnitude())
R=np.array(candidate['key_tcp_poses']['grasp'])[:3,:3];center=np.array(row['candidate_cube_center_base_m']);off=np.array([0,0,r['contact_offset_assumed_m']])
def cost(q):return Rotation.from_matrix(R.T@m.forward(q)[:3,:3]).magnitude()**2
def equality(q):
 t=m.forward(q);return t[:3,3]+t[:3,:3]@off-center
fit=minimize(cost,seed,method='SLSQP',bounds=list(zip(m.lower_bounds,m.upper_bounds)),constraints=[{'type':'eq','fun':equality}],options={'ftol':1e-12,'maxiter':300})
t=m.forward(fit.x);poses={};normal=-R[:,2]
for name,h in [('pregrasp',.055),('grasp',0),('lift',.105)]:
 target=t.copy();target[:3,3]+=normal*h;poses[name]=target.tolist()
out={'status':'unverified_calibration_offline_candidate','optimizer_success':bool(fit.success),'hardware_commands':0,'execution_authorized':False,'center_base_m':center.tolist(),'contact_residual_mm':float(np.linalg.norm(equality(fit.x))*1000),'orientation_change_from_ideal_topdown_deg':float(np.sqrt(cost(fit.x))*180/np.pi),'selected_yaw_variant':candidate['yaw_variant_deg'],'q_rad':fit.x.tolist(),'key_tcp_poses':poses,'pose_rpy_rad':{name:Rotation.from_matrix(np.array(mat)[:3,:3]).as_euler('xyz').tolist() for name,mat in poses.items()},'calibration_and_contact_offset_verified':False}
(p/'current_reachable_contact_candidate.json').write_text(json.dumps(out,indent=2));print({k:v for k,v in out.items() if k not in ['key_tcp_poses','q_rad','pose_rpy_rad']})
