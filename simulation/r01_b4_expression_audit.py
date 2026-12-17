"""Offline expression audit. No generated command is sent to a controller."""
import json
from pathlib import Path
from unittest.mock import patch
import mujoco as mj
import numpy as np
from scipy.spatial.transform import Rotation as R
from r01_shadow import Static,archived,samples
from r01_b2 import paths_of
from r01_api import resolve
root=Path('../../R01')
p,rows,states=archived(root,'K1')
s=Static(p/'actual.xml');s.reset(states[9,1:1+s.m.nq])
b=json.loads((root/'b1/shadow.json').read_text())['K1-10-32']
paths=paths_of(b)
e=next(json.loads(x) for x in (p/'69aeca7ecf7c49219fa915a7ef094ffd.jsonl').read_text().splitlines() if json.loads(x).get('kind')=='sample')
state=e['state'];out={}
with patch.object(mj,'mj_step',side_effect=AssertionError('integration prohibited')):
 for name,path in paths.items():
    values=[]
    for q in samples(path,.012):
        xyz,rot=s.fk(q)
        # The frozen interface accepts yaw only and forces tool Z down.
        z=rot.as_matrix()[:,2]
        tilt=float(np.arccos(np.clip(-z[2],-1,1)))
        values.append(tilt)
    node_errors=[]
    for q in path[1:]:
        xyz,rot=s.fk(q)
        mat=rot.as_matrix(); yaw=float(np.arctan2(mat[1,0],mat[0,0]))
        try:
            target=resolve(dict(frame='world',xyz_m=xyz.tolist(),yaw_world_rad=yaw),state)
            node_errors.append(dict(status='represented',angle=float((R.from_quat(target['quat'])*rot.inv()).magnitude())))
        except ValueError as ex:node_errors.append(dict(status=str(ex)))
    out[name]=dict(max_tilt_rad=max(values),samples=len(values),nodes=node_errors)
print(json.dumps(out,sort_keys=True))
