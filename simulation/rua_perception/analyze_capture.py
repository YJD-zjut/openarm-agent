"""Use actual RGB-D and body sensors, without simulator object state or scoring truth."""
import argparse,json,hashlib
from pathlib import Path
import numpy as np
from scipy.spatial.transform import Rotation
from rua_perception.observation import Observation,Identity
from rua_perception.state import SelfWorld

def analyze(root):
 out=[]
 for p in sorted(Path(root).glob('*-cameras.npz')):
  d=np.load(p);sha=hashlib.sha256(p.read_bytes()).hexdigest();sid='capture:'+sha;state=SelfWorld();time=float(d['time'])
  body=dict(state_id=sid,body_id='openarm_v1_sim',frame='world',time_s=time,tcp_m=d['eef'].tolist(),quat_xyzw=Rotation.from_matrix(d['tcp_basis'].reshape(3,3)).as_quat().tolist(),joint_names=d['arm_joint_names'].tolist() if 'arm_joint_names' in d else None,joint_position_rad=d['arm_q'].tolist(),joint_velocity_rad_s=d['arm_qvel'].tolist(),velocity_m_s=d['tcp_velocity_world_m_s'].tolist() if 'tcp_velocity_world_m_s' in d else None)
  state.record_body(body)
  for cam in ['d415','d435']:
   obs=Observation(Identity(sid,sid,cam,time,'world',str(p)),d[cam],d[cam+'_z'],d[cam+'_K'],d[cam+'_T'],dict(state_id=sid,time_s=time))
   state.attach(obs);record=dict(file=p.name,sha256=sha,camera=cam,body=state.body(sid),valid_pixels=int(obs.view.valid.sum()))
   # Fixed diagnostic ROI, not Agent intent or a target answer.
   try:
    seg=obs.segment_region([160,100,500,460]);record['segmentation']=seg['backend'];record['instances']=[]
    for inst in seg['instances']:
     try:record['instances'].append(dict(features=inst['features'],geometry=obs.geometry(inst['mask'])['geometry']))
     except ValueError as e:record['instances'].append(dict(error=str(e)))
   except (ValueError,RuntimeError) as e:record['error']=str(e)
   out.append(record)
 return out
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('root');a=p.parse_args();print(json.dumps(analyze(a.root),indent=2))
