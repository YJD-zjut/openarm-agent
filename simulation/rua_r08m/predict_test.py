"""Evaluate a new body model on recorded *inputs*, never open a command handle."""
import json
from pathlib import Path
import os
import sys
import time
import numpy as np
from PIL import Image
from rua_perception.observation import Identity,Observation
from .free_sweep import simulate,inspect_path,palm


def load_views(root,sid):
    record=json.loads((root/(sid+'.json')).read_bytes())
    body=json.loads((root/(sid+'.body.json')).read_bytes())['measurement']
    intr=json.loads((root/'camera_model.json').read_bytes())
    for cam,frm in record['frames'].items():
        k=intr[cam]
        K=np.array([[k['fx'],0,k['ppx']-.5],[0,k['fy'],k['ppy']-.5],[0,0,1.]])
        identity=Identity(sid,sid,cam,frm['sim_time'],'base','openarm_sim_rgbd')
        z=np.load(root/(sid+cam+'.npy'),allow_pickle=False)
        img=Image.open(root/(sid+cam+'.png')).convert('RGB')
        yield Observation(identity,np.asarray(img),z,K,np.array(frm['T_base_optical']),body)


def check(root):
    op,=json.loads((root/'operations.json').read_bytes())
    stage,=json.loads((root/'stages.json').read_bytes())
    views=list(load_views(root,op['observation_before']))
    with np.load(root/'physics.npz',allow_pickle=False) as z:
        t,q,v,u=[z[k] for k in ('time','qpos','qvel','ctrl')]
    start=stage['initial_time']
    i,=np.flatnonzero(np.abs(t-start)<1e-9)
    assert all(x.identity.time_s==start and np.allclose(x.body['joints']['position'],q[i,:18]) and np.allclose(x.body['joint_velocity'],v[i,:18]) for x in views)
    t0=time.monotonic()
    pred=simulate(q[i,:18],v[i,:18],u[i],np.array(stage['q_goal']))
    t1=time.monotonic()
    result=inspect_path(pred,views)
    t2=time.monotonic()
    # This comparison does not feed back into the prediction.
    indices=np.rint((t[i:]-start)*1000).astype(int)
    result.update(run=root.name,observed_samples=len(indices),timing=[t1-t0,t2-t1],
                  faces=len(palm()[1]),max_measured_delta_rad=np.max(abs(pred.tracked[indices,9:16]-q[i:,9:16])).item())
    return result


if __name__=='__main__':
    r=check(Path(sys.argv[1]))
    (Path(os.environ['R04_OUTPUT'])/'prediction.json').write_text(json.dumps(r,indent=2))
    print(r)
