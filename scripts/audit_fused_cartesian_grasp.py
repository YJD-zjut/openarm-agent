"""Nominal finger-cube audit for fused Cartesian samples; no hardware commands."""
import json,struct,yaml,numpy as np
from pathlib import Path
from scipy.spatial import ConvexHull
from scipy.optimize import linprog
from scipy.spatial.transform import Rotation
from controllers.serial_chain_kinematics import SerialChainKinematics
p=Path('logs/reference_pregrasp_20261129_rebound/after');path=json.load(open(p/'fused_cartesian_path.json'));fusion=json.load(open(p/'dual_camera_fused_preview.json'));candidate=json.load(open(p/'fused_reference_grasp_candidate.json'));row=fusion['rows'][0];center=np.array(candidate['grasp_tcp_matrix'])[:3,3]+np.array(candidate['grasp_tcp_matrix'])[:3,:3]@np.array(candidate['contact_offset_assumed_m']);m=SerialChainKinematics.from_urdf_file('generated/v10_bimanual_stock_gravity.urdf','right');hand=np.array(yaml.safe_load(Path('results/EASG-E03/new_handeye_20261127/candidate_hand.yaml').read_text())['calibration']['T_ee_camera']['matrix']);shift=np.eye(4);shift[2,3]=-.067;L=m.forward(json.load(open(p/'d435.json'))['joint_state']['position'])@shift@hand;corners=np.array(row['preview']['corners_camera_m'])@L[:3,:3].T+L[:3,3];normal=np.cross(corners[1]-corners[0],corners[3]-corners[0]);normal/=np.linalg.norm(normal);normal*=1 if normal[2]>0 else -1;x=corners[1]-corners[0];x-=normal*(x@normal);x/=np.linalg.norm(x);C=np.c_[x,np.cross(normal,x),normal];A=np.r_[C.T,-C.T];B=np.r_[C.T@center+.025,-C.T@center+.025]
b=Path('/home/yjd/openarm_ws/src/openarm_description/meshes/ee/openarm_hand/collision/finger.stl').read_bytes();count=struct.unpack_from('<I',b,80)[0];mesh=np.unique(np.concatenate([np.frombuffer(b,dtype='<f4',count=9,offset=84+i*50+12).reshape(3,3) for i in range(count)]),axis=0)*.001;finger=path['actual_finger_joint_m'];fingers=[mesh*np.array([1,sign,1])+[0,sign*(-.05+.006+finger),-.673001+.015-.067] for sign in [1,-1]]
rows=[];prev=None;maxjump=0
for i,point in enumerate(path['points']):
 q=np.array([point['positions'][path['joint_names'].index(n)] for n in m.joint_names]);t=m.forward(q)
 if prev is not None:maxjump=max(maxjump,float(np.max(np.abs(q-prev))))
 prev=q;checks=[]
 for v in fingers:
  world=v@t[:3,:3].T+t[:3,3];h=ConvexHull(world);hit=linprog(np.zeros(3),A_ub=np.r_[A,h.equations[:,:3]],b_ub=np.r_[B,-h.equations[:,3]],bounds=[(None,None)]*3,method='highs').success;checks.append(bool(hit))
 rows.append({'index':i,'finger_cube_overlap':checks})
out={'hardware_commands':0,'execution_authorized':False,'fraction':path['fraction'],'max_adjacent_joint_delta_rad':maxjump,'overlap_sample_indices':[r['index'] for r in rows if any(r['finger_cube_overlap'])],'waypoints':rows,'limitations':['Waypoint-only nominal finger hull audit; not continuous tool envelope','Contact center offset remains nominal','Stored target observation stale for execution','Camera-to-base metric accuracy not independently established','No tabletop/camera bracket swept-volume certificate']};(p/'fused_cartesian_geometry_audit.json').write_text(json.dumps(out,indent=2));print({k:v for k,v in out.items() if k not in ['waypoints','limitations']})
