"""Preregistered offline planning sensitivity, never provide model targets."""
from pathlib import Path
import json
import os
from collections import Counter
from itertools import product
import numpy as np
import mujoco as mj
from model import axes, make, pose
from plan import Planner, Rot, collisions

out=Path(os.environ['R04_OUTPUT'])
run=Path('runs/10ec075228e94869945ef27d5b4ecd37')
def read(name):
    return json.loads((run/name).read_bytes())

sid='3629e706a081470f8b4514c90061d5d5'
fixture=read('config.json')
u0,v0=fixture['objects'][1][:2]
m=make(fixture)
with np.load(run/'physics.npz',allow_pickle=False) as a:
    qend=a['qpos'][-1].copy()
qend[:18]=read('operations.json')[-1]['actual_after']['joint_state']['position']
item=read(sid+'.surfaces.json')['d415'][0]
original=[c for c in read('candidates.json') if c['snapshot_id']==sid]
assert len(original)==64
addr=read('layout.json')['block1']
blue=fixture['objects'][0][:2]
def compare(u,v):
    d=mj.MjData(m)
    d.qpos[:]=qend
    offset=axes@np.array([u-u0,v-v0,0])
    d.qpos[addr:addr+3]+=offset
    mj.mj_forward(m,d)
    point=np.array(item['top'])+offset-axes[:,2]*.010
    row=dict(local_uv_m=[u,v],nominal_spacing_m=float(np.linalg.norm(np.subtract([u,v],blue))),
             initial_collision=collisions(m,d),stages=Counter(),clear_yaws=Counter(),first_pairs=Counter())
    pl=Planner(m)
    for c in original:
        R=axes@Rot.from_euler('ZX',[item['yaw']+np.deg2rad(c['yaw_deg']),np.pi]).as_matrix()
        q=pl.ik(pose(point,R),c['seed'])
        stage='contact_ik'
        if q is not None:
            pre=pl.ik(pose(point+axes[:,2]*.081,R),q)
            stage='approach_ik'
            if pre is not None:
                bad=pl.check(d,[d.qpos[9:16],pre,pre,q,pre])
                if bad:
                    stage='collision'
                    row['first_pairs']['/'.join(bad[0][:2])]+=1
                else:
                    stage='clear'
                    row['clear_yaws'][c['yaw_deg']]+=1
        if (u,v)==(u0,v0):
            assert stage==c['stage']
        row['stages'][stage]+=1
    return row

rows=[]
for u,v in [(u0,v0),*product([-.115,.115],[.014,-.036,-.086])]:
    r=compare(u,v)
    rows.append(r)
    print(u,v,round(r['nominal_spacing_m'],3),r['stages'],r['clear_yaws'],flush=True)
    (out/'layout.json').write_text(json.dumps(rows,indent=2))
