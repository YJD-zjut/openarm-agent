"""A04 diagnostic. Replay only the original geometric query at archived qpos."""
import json,sys,gzip
from pathlib import Path
from backend import make,mj,pose,fk,Planner,contact_name
import numpy as np

p=Path(sys.argv[1])
read=lambda n:json.loads((p/(n+'.json')).read_bytes())
cfg=read('config')
m=make(cfg)
d=mj.MjData(m)
w=read('window')['T1']
d.qpos[:]=w['qpos']
mj.mj_forward(m,d)
a=read('layout')['block0']
assert np.allclose(d.qpos[a:a+3],d.body('object0').xpos)
planner=Planner(m)
planner.support=True
planner.allowed='block0'
b=d.body('object0')
planner.payload=(a,np.linalg.inv(fk(d))@pose(b.xpos,b.xmat.reshape(3,3)))
for label,q in [('zero',d.qpos[9:16]),('lift',read('stages')[0]['q_goal'])]:
    print(label,planner.check(d,[d.qpos[9:16],q]))
for c in d.contact:
    print('archived qpos',*[contact_name(m,g) for g in c.geom],float(c.dist))
for obj in ('block0','block1'):
    rows=[r for r in map(json.loads,gzip.open(p/'solve.jsonl.gz')) if r['target']==obj and .25<=r['solve_s']<.45]
    assert not any(c['role']=='hand' for r in rows for c in r['contacts'])
    gaps=[min(c['gap_m'] for c in r['contacts'] if c['role']=='table') for r in rows]
    print(obj,len(rows),'untouched mm min,median,max',np.quantile(gaps,[0,.5,1])*1000)
