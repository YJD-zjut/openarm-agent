import json,math
import numpy as np
from pathlib import Path
from r03b_path import trace,target
from r03_fixed import inputs,rows
from r01_shadow import Static
from r01_shadow_check import hand
import mujoco as mj

def distances(points,ref):
    a=ref[:-1]
    v=ref[1:]-a
    diff=points[:,None]-a
    t=np.clip((diff*v).sum(2)/np.maximum((v*v).sum(1),1e-20),0,1)
    return np.linalg.norm(diff-v*t[:,:,None],axis=2).min(1)

def path(p):
    q=np.array(target()['pred']['joints'])
    s=Static(p/'actual.xml')
    s.reset(s.d.qpos.copy())
    a=trace(p)[9:]
    j=a[:,1:8]
    def pos(x):return np.array([s.fk(i)[0] for i in x])
    x=pos(j);y=pos(q)
    def centers(joints,gaps):
        seq=[]
        for jo,g in zip(joints,gaps):
            s.d.qpos[:9]=np.r_[jo,g]
            mj.mj_fwdPosition(s.m,s.d)
            seq.append(s.d.geom_xpos[ids].copy())
        return np.array(seq)
    ids=list(hand(s.m))
    h=centers(j,a[:,8:10])
    r=centers(q,[a[0,8:10]]*len(q))
    return dict(steps=len(j)-1,tcp_mm=1000*max(distances(x,y)),joint_rad=max(distances(j,q)),
        end_mm=1000*math.dist(x[-1],target()['cmd']['xyz']),
        geom_center_peak_mm={str(g):1000*max(distances(h[:,i],r[:,i])) for i,g in enumerate(ids)},
        peak_rad_s=abs(np.diff(j,axis=0)).max()/.05,
        sample_mm=1000*np.linalg.norm(x[:,None]-y,axis=2).min(1).max(),
        tcp_series=distances(x,y).tolist())

def latch(p):
    records=list(rows(p/'evaluation/a11.jsonl'))
    first=next(r for r in records if r['error'])
    tail=records[records.index(first):]
    return dict(first=first['index'],end_time=tail[-1]['time'],after=[dict(index=r['index'],ms=round((r['time']-first['time'])*1000,3),
            mm=1000*math.dist(r['tcp'],first['tcp']),pairs=[z[2:4] for z in r['pairs'] if any(g in range(12,18) for g in z[2:4])],
            jaw=r['ctrl'],action=r['action']) for r in tail])

def hold(k):
    p=Path('runs')/json.load(open('r02_evidence/E/ledger.json'))[k]['id']
    t=list(rows(p/'evaluation/trace.jsonl'))
    end=list(rows(p/'control/audit.jsonl'))[1]['end46']['eef']
    s=Static(p/'actual.xml')
    s.reset(s.d.qpos.copy())
    return [dict(step=r['step'],u=r['u'],mm=math.dist(s.fk(np.array(r['state'][1:8]))[0],end)*1000) for r in t[46:59]]

def root(k):return Path(Path('/tmp/r03b',k).read_text().splitlines()[0])
if __name__=='__main__':
    out={k:path(root(k)) for k in ['direct','segments']}
    out.update({k:hold(k) for k in ['D1','D2']})
    out['read']=latch(dict(inputs())['read3302'])
    out['online']=latch(root('plan3302'))
    print(json.dumps(out,indent=1))
