"""Offline native IK on an original encoder snapshot; no dynamics or action dispatch."""
import hashlib,json,os
from pathlib import Path
import mujoco as mj
import numpy as np
from scipy.spatial.transform import Rotation
from model import make
from plan import Planner,fk
from backend import target

def main(root,turn):
 p=Path(root);turn=int(turn);response=p/f'{turn}.response.json'
 c=json.loads(response.read_bytes())['choices'][0]['message']['tool_calls'][0]
 assert c['function']['name']=='check_motion';a=json.loads(c['function']['arguments']);sid=a['snapshot_id'];bodyfile=p/(sid+'.body.json');body=json.loads(bodyfile.read_bytes())['measurement'];cfg=json.loads((p/'config.json').read_bytes())
 m=make(cfg);d=mj.MjData(m);joints=body['joints'];assert len(joints['name'])==18
 for i,(name,value) in enumerate(zip(joints['name'],joints['position'])):
  joint=m.joint(name);assert joint.qposadr[0]==i;d.qpos[i]=value
 mj.mj_forward(m,d);T=fk(d);assert np.allclose(T[:3,3],body['tcp_m'],rtol=0,atol=1e-12)
 assert np.allclose(T[:3,:3],Rotation.from_quat(body['quat_xyzw']).as_matrix(),rtol=0,atol=1e-12)
 planner=Planner(m);seed=d.qpos[9:16].copy();qpos=d.qpos.copy();goals=[]
 nominal=target(T,a)
 for label,goal in [('actual_original_request',nominal),('identity_query',T)]:
  q=planner.ik(goal,seed);goals.append(dict(label=label,goal_tcp_base_m=goal[:3,3].tolist(),found=q is not None,joints=None if q is None else q.tolist()))
 assert not goals[0]['found'] and goals[1]['found']
 probes=[]
 for axis in range(3):
  for sign in (-1,1):
   goal=T.copy();goal[axis,3]+=.02*sign;q=planner.ik(goal,seed)
   probes.append(dict(axis=axis,delta_m=sign*.02,found=q is not None))
 assert d.time==0 and np.array_equal(d.qpos,qpos)
 report=dict(contributor='Monitor',original_run=p.name,original_turn=turn,response_sha256=hashlib.sha256(response.read_bytes()).hexdigest(),body_sha256=hashlib.sha256(bodyfile.read_bytes()).hexdigest(),original_args=a,recorded_time_s=body['time_s'],current_tcp_base_m=T[:3,3].tolist(),same_encoder_fk_reproduced=True,goals=goals,developer_symmetric20mm_IK_only_probes=probes,model_calls=0,physical_integrations=0,action_dispatches=0,scope='Original Planner.ik and unchanged bounds/solver/tolerance, compiled native model and recorded18 joint positions. No collision/path/load/support check and no full dynamic-world reconstruction; found IK does not grant motion. Failed local solver is not proof of global unreachability; local probes are developer diagnostics not Agent decisions or answers, never sent online. Original A16 remains frozen and autonomous.')
 Path(os.environ['R04_OUTPUT'],'audit.json').write_text(json.dumps(report,indent=2));print('original FK and IK rejection reproduced; local IK-only capabilities separated from global impossibility')
if __name__=='__main__':
 import sys
 main(*sys.argv[1:])
