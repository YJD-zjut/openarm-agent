import os
import json,yaml,numpy as np
from pathlib import Path
from scipy.spatial.transform import Rotation
from controllers.serial_chain_kinematics import SerialChainKinematics
p=Path(os.environ.get('OPENARM_GRASP_PREVIEW_DIR','results/gpt_agent_api_review/gpt_6_2_sol/pregrasp_refresh_1795935106'));g=json.load(open(p/'current_geometry.json'));f=g['faces']['d435'];v=f['optical_preview'];assert v['status']=='optical_preview'
m=SerialChainKinematics.from_urdf_file('generated/v10_bimanual_stock_gravity.urdf','right');q=json.load(open(p/'d435.json'))['joint_state']['position'];tcp=m.forward(q);h=np.array(yaml.safe_load(Path('results/EASG-E03/new_handeye_20261127/candidate_hand.yaml').read_text())['calibration']['T_ee_camera']['matrix']);shift=np.eye(4);shift[2,3]=-.067;B=tcp@shift@h;corners=np.array(v['corners_camera_m'])@B[:3,:3].T+B[:3,3];up=B[:3,:3]@np.array(f['normal_camera']);up*=1 if up[2]>0 else -1;approach=-up;center=corners.mean(0)-up*.025;y=corners[1]-corners[0];y-=approach*(y@approach);y/=np.linalg.norm(y);R=np.c_[np.cross(y,approach),y,approach];candidates=[]
for angle in [0,90,180,270]:
 rot=R@Rotation.from_euler('z',angle,degrees=True).as_matrix();poses={}
 for name,height in [('pregrasp',.055),('grasp',0),('lift',.105)]:
  t=np.eye(4);t[:3,:3]=rot;t[:3,3]=center+up*height-rot@np.array([0,0,.0134202646484]);poses[name]=t.tolist()
 candidates.append({'yaw_variant_deg':angle,'key_tcp_poses':poses})
r={'source':'Current D435 selected face + same-frame actual depth, original real hand-eye calibration','geometry_verified':False,'execution_authorized':False,'contact_offset_assumed_m':.0134202646484,'rows':[{'candidate_cube_center_base_m':center.tolist(),'grasp_candidates':candidates}]};(p/'local_primary_geometry.json').write_text(json.dumps(r,indent=2));(p/'d415_primary_geometry.json').write_text(json.dumps({**r,'compatibility_filename_note':'Actual source D435, not D415; name retained for existing preview solver only'},indent=2));print(center)
