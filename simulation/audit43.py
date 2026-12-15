"""Offline inventory of locally extracted simulation records. Run from simulation."""
from pathlib import Path as P
import hashlib,json,collections,sys
import numpy as np
from scipy.spatial.transform import Rotation as R
root=P('../../..').resolve()
read=lambda p:json.loads(p.read_bytes())
sha=lambda b:hashlib.sha256(b).hexdigest()
def write(r):print(json.dumps(r,ensure_ascii=False))
def final(d,t):
    for p in sorted((x for x in d.glob('*.npz') if x.stem.isdecimal()),key=lambda x:int(x.stem),reverse=True):
        with np.load(p,allow_pickle=False) as a:
            if 'error' not in a or str(a['error'])!='endpoint_residual':continue
            h=a['history'];n=int(a['steps']);end=a['eef'];q=a['quat']
        z=dict(file=p.name,n=n,updates=len(h))
        if len(h)!=54 or n>len(t):return z
        u=np.array([r['u'] for r in t[n-54:n]])
        cfg=read(d/'config.json') if (d/'config.json').exists() else {}
        if cfg.get('servo','old')!='old' or cfg.get('coeff'):return z
        # Recover intersection of interval constraints from all clipped commands.
        lo=np.full(3,-np.inf);hi=-lo
        for v,c in zip(h,u):
            b=v[:3]+c[:3]/38
            lo=np.where(c[:3]>-.53,np.maximum(lo,b),lo)
            hi=np.where(c[:3]<.53,np.minimum(hi,b),hi)
        if np.max(lo-hi)>1e-7 or np.max(abs(u[:,:3]))>.5300001:
            if np.max(abs(u[-1,:3]))>=.53:return z
            x=h[-1,:3]+u[-1,:3]/16
            delta=x-h[:,:3]
            gain=np.where(np.linalg.norm(delta,axis=1)<.035,16,38)
            if np.max(abs(np.clip(delta*gain[:,None],-.53,.53)-u[:,:3]))>1e-7:return z
            lo=hi=x;z['conditional_near_gain']=16
        lb=np.linalg.norm(np.maximum(0,np.maximum(lo-end,end-hi)))
        z.update(lower_mm=1000*lb,final_speed_mm_s=20000*np.linalg.norm(end-h[-1,:3]),last_grip=float(u[-1,-1]))
        angle_lb=max(0.,np.linalg.norm(u[-1,3:6])/3.5-(R.from_quat(q)*R.from_quat(h[-1,3:]).inv()).magnitude())
        z['angle_lower_rad']=angle_lb
        if angle_lb>.0450001 or lb>.0030001:z['verdict']='outside'
        if np.max(abs(lo-hi))<1e-7:
            x=(lo+hi)/2
            z['mm']=1000*np.linalg.norm(x-end)
            if np.max(abs(u[-1,3:6]))<.35:
                rot=R.from_rotvec(u[-1,3:6]/3.5)*R.from_quat(h[-1,3:])
                w=(rot*R.from_quat(h[:,3:]).inv()).as_rotvec()
                if np.max(abs(u[:,3:6]-np.clip(3.5*w,-.35,.35)))<1e-7:
                    z['rad']=(rot*R.from_quat(q).inv()).magnitude()
                    z['verdict']='inside' if z['mm']<3 and z['rad']<.045 else 'outside'
        return z
    return {}
ptr=collections.defaultdict(list)
for p in sorted(root.rglob('run.json')):
    try:ptr[read(p)['run']].append(str(p.parent.relative_to(root)))
    except Exception:continue
for d in sorted({p.parent for p in root.rglob('events.json')}|{p.parent.parent for p in root.rglob('evaluation/trace.jsonl')}):
    r=dict(path=str(d.relative_to(root)),run=d.name,refs=ptr.get(d.name,[]))
    try:
        e=d/'events.json';tr=d/'evaluation/trace.jsonl';cfg=d/'config.json'
        if cfg.exists():
            c=read(cfg);r['config_sha']=sha(cfg.read_bytes());r['fixture']={k:c[k] for k in ('fixture14','initial','suite12','task','servo') if k in c}
        if e.exists():
            r['events_sha']=sha(e.read_bytes());a=read(e)
            if isinstance(a,dict):
                r['termination']=a.get('termination')
                calls=a.get('calls',[])
                r['tools']=[(v.get('tool'),v['result'].get('reason'),v['result'].get('status')) for v in calls if isinstance(v,dict) and isinstance(v.get('result'),dict)]
        if tr.exists():
            b=tr.read_bytes();r['trace_sha']=sha(b)
            t=list(map(json.loads,b.splitlines()));r['steps']=len(t)
            if t:r['official_last']=t[-1].get('success')
            if e.exists() and b'endpoint_residual' in e.read_bytes():r['endpoint']=final(d,t)
        j=d/(d.name+'.jsonl')
        if j.exists():r['sources']=sorted(set(str(x.get('source')) for x in map(json.loads,j.read_text().splitlines()) if x.get('kind')=='proposal'))
    except Exception as exc:r['error']=type(exc).__name__
    write(r)
