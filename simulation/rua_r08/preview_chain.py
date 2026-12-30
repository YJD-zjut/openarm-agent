"""Replay only archived pre-action IK. Identify the actual local stopping predicate(s)."""
import json,sys,math
from pathlib import Path
import numpy as np
from scipy.spatial.transform import Rotation,Slerp
from r01_shadow import Static
from rua_r06.reconcile import lines

def evaluate(k,q,goal):
    x,R=k.fk(q)
    y=np.array(goal['xyz'])
    rot=Rotation.from_quat(goal['quat'])
    n=max(1,math.ceil(math.dist(x,y)/.005),math.ceil((rot.inv()*R).magnitude()/.05))
    interp=Slerp([0,1],Rotation.concatenate([R,rot]))
    for i,u in enumerate(np.linspace(0,1,n+1)[1:],1):
        j,mm,rad=k.ik(q,((1-u)*x+u*y,interp(u)))
        m=max(abs(j-q))
        why=[a for a,t in [('position',mm>1),('orientation',rad>.01),('increment',m>.3)] if t]
        if why:return dict(samples=i,expected=n+1,why=why,mm=mm,rad=rad,jump=m)
        q=j
    return dict(samples=n+1,expected=n+1,why=[])

def check(p):
    k=Static(p/'actual.xml')
    events=lines(next(p.glob('?'*32+'.jsonl')))
    snapshots={};rows=[]
    for e in events:
        if e['kind']=='sample':snapshots[e['snapshot_id']]=e['source_index']
        if e['kind']!='workspace_plan':continue
        r=e['record'];v=r['prediction']
        if 'via' in r['args']:continue
        with np.load(p/f"{snapshots[r['snapshot']]}.npz",allow_pickle=False) as d:
            k.d.qpos[:7]=d['arm_q']
            k.d.qpos[7:9]=d['jaw']
            k.reset(k.d.qpos.copy())
            x=evaluate(k,d['arm_q'],v['target'])
        assert x['samples']==v['samples'] and x['expected']==v['expected'],r['ref']
        rows.append(dict(ref=r['ref'],state=r['state'],**x))
    return rows
if __name__=='__main__':print(json.dumps(check(Path(sys.argv[1])),indent=2))
