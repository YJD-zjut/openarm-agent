"""Reconstruct a rigid offline payload at a witnessed hold. Never dispatch."""
from pathlib import Path
import json, hashlib, sys
from collections import Counter
import numpy as np
import mujoco as mj
from scipy.spatial.transform import Rotation
from plan import Planner, fk, pose, PADS
from model import make

root=Path(sys.argv[1])
raw=Path(sys.argv[2]).read_bytes()
source=json.loads(raw)
assert source['run']==root.name
for name,digest in source['sha'].items():
    assert hashlib.sha256((root/name).read_bytes()).hexdigest()==digest
cfg=json.loads((root/'config.json').read_bytes())
m=make(cfg)
layout=json.loads((root/'layout.json').read_bytes())
assert len(layout)==1
obj,addr=next(iter(layout.items()))
assert addr==18 and m.nq==25
physics=root/'physics.npz'
with np.load(physics,allow_pickle=False) as a:
    print('arrays',a.files,flush=True)
    def get(names):
        return a[next(n for n in names if n in a.files)]
    q=get(['qpos','q','positions'])
    times=get(['time','t','times','sim_s','time_s']).reshape(-1)
assert q.shape==(len(times),m.nq)
table=m.geom('front_table').id
rows=[]
for a in source['rows']:
    if not a.get('lower'):
        continue
    r=json.loads(json.loads((root/f"{a['turn']}.request.json").read_bytes())['messages'][-1]['content'])
    body=json.loads((root/(r['observation_before']+'.body.json')).read_bytes())['measurement']
    joints=body['joints']
    assert all(m.joint(n).qposadr[0]==i for i,n in enumerate(joints['name']))
    indices=np.flatnonzero((np.abs(times-body['time_s'])<1e-8)&(np.max(abs(q[:,:18]-joints['position']),axis=1)<1e-8))
    assert len(indices)>0, 'no exact measured hold; do not substitute nearest sample'
    assert np.max(abs(q[indices]-q[indices[0]]))<1e-8
    idx=int(indices[0])
    start=mj.MjData(m)
    start.qpos[:]=q[idx]
    mj.mj_forward(m,start)
    T=fk(start)
    assert np.max(np.abs(T-np.array(r['body']['start_tcp'])))<1e-8
    assert np.max(np.abs(start.qpos[9:16]-a['q0']))<1e-8
    quat=np.roll(start.qpos[addr+3:addr+7],-1)
    rel=np.linalg.inv(T)@pose(start.qpos[addr:addr+3],Rotation.from_quat(quat).as_matrix())
    planner=Planner(m)
    planner.allowed=obj
    planner.payload=(addr,rel)
    row=dict(turn=a['turn'],yaw=a['yaw'],tilt=a['tilt'],index=idx,t_s=float(times[idx]),
             relative=rel.tolist(),checks={})
    u,v=np.array(a['carry']['q']),np.array(a['lower']['q'])
    initial=start.qpos[9:16].copy()
    for stage,path in [('carry',[initial,u]),('lower',[u,v]),('withdraw',[v,u])]:
        if stage=='lower':
            planner.support=True
        if stage=='withdraw':
            after=mj.MjData(m)
            after.qpos[:]=planner.test.qpos
            after.qpos[16:18]=.044
            planner.allowed=planner.payload=None
            start=after
        bad=planner.check(start,path)
        row['checks'][stage]=[list(x) for x in bad] if bad else []
        if bad:
            row['first_blocked']=stage
            break
        if stage=='lower':
            end=planner.test
            mj.mj_forward(m,end)
            row['payload_table_contacts_mm']=[float(c.dist)*1000 for c in end.contact
                if table in c.geom and any(m.geom(i).name.startswith(obj) for i in c.geom)]
    rows.append(row)
assert len(rows)==24
summary={turn:dict(Counter(r.get('first_blocked','no_rejection') for r in rows if r['turn']==turn)) for turn in (26,29)}
print(summary)
Path('result.json').write_text(json.dumps(dict(run=root.name,angle_sha=hashlib.sha256(raw).hexdigest(),
    physics_sha=hashlib.sha256(physics.read_bytes()).hexdigest(),version=mj.__version__,summary=summary,rows=rows,
    scope='Offline measured relative object pose, native Planner.check defaults. Not exact original registration, extra clearance, physical support, dynamics, release or execution authorization.'),indent=2))

