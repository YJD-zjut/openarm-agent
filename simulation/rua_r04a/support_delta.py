"""Counterfactual geometry only. Never feeds a target or permission to the planner."""
import json
import os
from pathlib import Path
import numpy as np
from backend import make, mj, fk, pose, contact_name, Planner

p=Path('runs/2716547e641b4c3ea5e70ad74dc8ab19')
read=lambda name:json.loads((p/(name+'.json')).read_bytes())
m=make(read('config'))
d=mj.MjData(m)
d.qpos[:]=read('window')['T1']['qpos']
mj.mj_forward(m,d)
addr=read('layout')['block0']
b=d.body('object0')
start=fk(d)
planner=Planner(m)
planner.support=True
planner.allowed='block0'
planner.payload=addr,np.linalg.inv(start)@pose(b.xpos,b.xmat.reshape(3,3))
q0=d.qpos[9:16].copy()

def trace(q):
    bad=planner.check(d,[q,q])
    check=planner.test
    contacts=[float(c.dist) for c in check.contact
              if {contact_name(m,j) for j in c.geom}=={'block0','front_table'}]
    return dict(q=q.tolist(),gap=min(contacts,default=None),bad=bad,
                tcp_delta=(fk(check)[:3,3]-start[:3,3]).tolist())

initial=trace(q0)
assert initial['gap']<0 and initial['bad']
out={}
for name,mm in [('zero',0),('up',5),('down',-5),('lateral',5),('historic_goal',None)]:
    target=start.copy()
    if mm is not None:
        target[0 if name=='lateral' else 2,3]+=mm/1000
    q1=(q0 if name=='zero' else planner.ik(target,q0)) if mm is not None else np.asarray(read('stages')[0]['q_goal'])
    if q1 is None:
        out[name]=dict(ik=False)
        continue
    blocked=planner.check(d,[q0,q1])
    # Oversample the original sweep only for attribution, no off-grid acceptance rule.
    series=[trace(q) for q in np.linspace(q0,q1,1+4*(1+int(max(abs(q1-q0))/.015)))]
    extra=max([0.]+[initial['gap']-v['gap'] for v in series if v['gap'] is not None])
    other=[i for i,v in enumerate(series) if any(pair[:2]!=('payload','support') for pair in v['bad'])]
    out[name]=dict(ik=True,original=blocked,extra_overlap_proxy_m=extra,other_bad_samples=other,samples=series)
    print(name,'initial',initial['gap'],'end',series[-1]['gap'],'added',extra,'other',len(other),
          'delta',series[-1]['tcp_delta'],'original',blocked)
assert out['zero']['extra_overlap_proxy_m']==0
assert out['down']['extra_overlap_proxy_m']>out['up']['extra_overlap_proxy_m']
assert np.array_equal(d.qpos,read('window')['T1']['qpos'])
Path(os.environ['R04_OUTPUT'],'summary.json').write_text(json.dumps(out,indent=2))
