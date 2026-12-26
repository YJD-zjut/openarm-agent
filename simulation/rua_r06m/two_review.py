"""Isolate incoming-path and endpoint collision without touching the original world."""
from collections import Counter
from hashlib import sha256
import json
import os
from pathlib import Path

import mujoco as mj
import numpy as np
from model import axes, make, pose
from plan import Planner, PADS, Rot, fk

out=Path(os.environ['R04_OUTPUT'])
root=Path('runs/10ec075228e94869945ef27d5b4ecd37')
def read(name):
    return json.loads((root/name).read_bytes())

a=json.loads((out.parent/'M05-R06TWO1/result.json').read_bytes())
assert a['run']==root.name and a['records'][-1]['response']['error']=='candidate_search_exhausted'
sid=a['records'][-1]['args']['snapshot_id']
item=read(sid+'.surfaces.json')['d415'][a['records'][-1]['args']['index']]
cfg=read('config.json')
m=make(cfg)
d=mj.MjData(m)
with np.load(root/'physics.npz',allow_pickle=False) as ar:
    t=ar['time'].reshape(-1)
    q=ar['qpos']
    d.qpos[:]=q[-1]
body=read(sid+'.body.json')['measurement']
joint=read('operations.json')[-1]['actual_after']['joint_state']['position']
d.qpos[:18]=joint
mj.mj_forward(m,d)
np.testing.assert_allclose(fk(d)[:3,3],body['tcp_m'],atol=1e-9,rtol=0)
data=dict(run=root.name,snapshot=sid,body_s=body['time_s'],last_object_sample_s=float(t[-1]),
          source='Final 18 joint positions from actual_after; two objects from last recorded physics sample.',
          files={p.name:sha256(p.read_bytes()).hexdigest() for p in root.iterdir() if p.is_file()})
contacts=read('contacts.json')
assert len(contacts)==len(t)
data['motion']={}
for name,addr in read('layout.json').items():
    xyz=q[:,addr:addr+3]
    related=[{e for pair in row if name in pair for e in pair} for row in contacts]
    off=[i for i,r in enumerate(related) if PADS<=r and 'front_table' not in r]
    support=[]
    for i in reversed(range(len(t))):
        if 'front_table' not in related[i] or related[i]&PADS:break
        support.append(i)
    start=int(np.searchsorted(t,.45-1e-9))
    data['motion'][name]=dict(initial_m=xyz[start].tolist(),final_m=xyz[-1].tolist(),
        max_shift_m=float(np.linalg.norm(xyz[start:]-xyz[start],axis=1).max()),
        off_table_bilateral=len(off),max_lift_m=float(xyz[off,2].max()-xyz[start,2]) if off else None,
        horizontal_change_m=float(np.linalg.norm((xyz[-1]-xyz[start])[:2])),
        support_tail_s=float(t[-1]-t[support[-1]]) if support else 0.,
        support_extent_m=np.ptp(xyz[support],axis=0).tolist() if support else None)
stages={x['label']:x for x in read('stages.json') if 'actual_tcp' in x}
data['withdraw_dz_m']=stages['withdraw']['actual_tcp'][2][3]-stages['release']['actual_tcp'][2][3]
(out/'motion.json').write_text(json.dumps(data,indent=2))
print(data['motion'],flush=True)
pl=Planner(m)
start=d.qpos[9:16].copy()
rows=[]
center=np.array(item['top'])-axes[:,2]*.010
for c in read('candidates.json'):
    if c['snapshot_id']!=sid:continue
    rotation=axes@Rot.from_euler('ZX',[item['yaw']+np.deg2rad(c['yaw_deg']),np.pi]).as_matrix()
    q=pl.ik(pose(center,rotation),c['seed'])
    row=dict(yaw_deg=c['yaw_deg'],recorded_stage=c['stage'],rejected=c['rejected'])
    rows.append(row)
    if q is None:
        row['stage']='contact_ik'
    else:
        u=pl.ik(pose(center+axes[:,2]*.081,rotation),q)
        if u is None:
            row['stage']='approach_ik'
        else:
            paths=dict(start_to_approach=[start,u],approach=[u,u],down=[u,q],closure=[q,q],up=[q,u])
            row['blocks']={k:pl.check(d,path) for k,path in paths.items()}
            first=next((v for v in row['blocks'].values() if v),None)
            row['stage']='collision' if first else 'clear'
            row['first_pairs_match']=bool(first and [list(v[:2]) for v in first]==[v[:2] for v in c['rejected']])
    row['stage_match']=row['stage']==c['stage']
summary=dict(attempts=len(rows),matched=sum(r['stage_match'] for r in rows),
             first_pairs=sum(r.get('first_pairs_match',False) for r in rows),
             stages=Counter(r['stage'] for r in rows),
             blocked=Counter(k for r in rows for k,v in r.get('blocks',{}).items() if v))
(out/'review.json').write_text(json.dumps(dict(summary=summary,rows=rows),indent=2))
print(summary)
assert summary['attempts']==summary['matched']==64
assert summary['first_pairs']==summary['stages']['collision']
