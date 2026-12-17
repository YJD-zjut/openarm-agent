"""Offline oracle path consistency audit. This does not approve execution."""
import json
from pathlib import Path
from unittest.mock import patch
import mujoco as mj
import numpy as np
from scipy.spatial.transform import Rotation as R
from r01_shadow import Static, archived
from r01_b2 import paths_of
from r01_b4_archive import audit
from r01_b4_proposal import prepare

root=Path('../../R01')
p,rows,states=archived(root,'K1')
s=Static(p/'actual.xml')
s.reset(states[9,1:1+s.m.nq])
e=next(json.loads(x) for x in (p/'69aeca7ecf7c49219fa915a7ef094ffd.jsonl').read_text().splitlines() if json.loads(x).get('kind')=='sample')
with np.load(p/'1.npz',allow_pickle=False) as packet:
    scene=audit(e,packet)
b=json.loads((root/'b1/shadow.json').read_text())['K1-10-32']
paths=paths_of(b)
cmd=rows[1]['cmd']
intent=dict(kind='tcp_goal',frame='world_m',xyz=cmd['xyz'],quat=cmd['quat'])
proposal=prepare(intent,e['state'],[cmd['xyz']],scene)

def check(path,goal_xyz,goal_quat):
    if path.ndim!=2 or path.shape[1]!=7 or len(path)<2 or not np.isfinite(path).all():
        raise ValueError('invalid_path')
    if not np.allclose(path[0],states[9,1:8],atol=1e-12,rtol=0):
        raise ValueError('start_mismatch')
    x,r=s.fk(path[-1])
    pos=float(np.linalg.norm(x-goal_xyz))
    ang=float((r*R.from_quat(goal_quat).inv()).magnitude())
    if pos>0.0001 or ang>0.000625:raise ValueError('endpoint_mismatch')
    return dict(position_m=pos,rotation_rad=ang)

with patch.object(mj,'mj_step',side_effect=AssertionError('integration prohibited')):
    out={name:check(path,np.array(cmd['xyz']),cmd['quat']) for name,path in paths.items()}
    for mode in ('start','position','orientation','invalid'):
        path=paths['rrt'].copy(); xyz=np.array(cmd['xyz']);quat=cmd['quat']
        if mode=='start':path[0,0]+=.01
        if mode=='position':xyz[0]+=.01
        if mode=='orientation':quat=[0,1,0,0]
        if mode=='invalid':path[1,0]=float('nan')
        try:check(path,xyz,quat)
        except ValueError:continue
        raise AssertionError(mode)
print(json.dumps(dict(paths=out,negative_controls=4,proposal_digest=proposal['digest'],scene_integrity=scene['integrity'],path_source='privileged offline B1',safety='not established')))
