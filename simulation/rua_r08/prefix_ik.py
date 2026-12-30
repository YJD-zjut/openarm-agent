"""Read-only paired endpoint diagnostic on an immutable prefix."""
import json,sys,hashlib
from pathlib import Path
import numpy as np
from scipy.spatial.transform import Rotation
from r01_shadow import Static

def audit(p,step=695):
    out={}
    def prefix(file,n):
        with (p/file).open('rb') as f:
            raw=[next(f) for _ in range(n)]
        out[file]=hashlib.sha256(b''.join(raw)).hexdigest()
        return list(map(json.loads,raw))
    a=prefix('control/audit.jsonl',18)
    trace=prefix('evaluation/trace.jsonl',step)
    assert a[-1]['end']==step==trace[-1]['step']
    s=Static(p/'actual.xml')
    states=np.asarray([r['state'][1:s.m.nq+1] for r in trace])
    assert a[0]['action']=='reset'
    control=states[a[0]['end']-1,:7]
    rows=[]
    for i,op in enumerate(a):
        if i==0 or 'xyz' not in op['cmd']:continue
        t=op['start'];u=op['end']
        assert t==a[i-1]['end']
        s.reset(states[t-1])
        target=(np.array(op['cmd']['xyz']),Rotation.from_quat(op['cmd']['quat']))
        old=states[t-1,:7]
        sols=[]
        for seed in (old,control):
            q,mm,rad=s.ik(seed,target)
            sols.append(dict(mm=mm,rad=rad,q4=q[3],hits=s.hits(q)))
        end=s.fk(states[u-1,:7])[0]
        rows.append(dict(step=u,command=op['cmd']['xyz'],fk_error_mm=float(np.linalg.norm(end-target[0])*1000),
            q4=states[u-1,3],q4_beyond=int((states[t:u,3]>s.hi[3]).sum()),solutions=sols))
    return dict(run=p.name,hashes=out,q4_max=s.hi[3],rows=rows,scope='S005 first 695 steps, static endpoints only. Seeds from prior state and post-reset. Not path or controller evidence.')
if __name__=='__main__':print(json.dumps(audit(Path(sys.argv[1])),indent=2,allow_nan=False))
