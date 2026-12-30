"""Diagnostic only. Explicitly privileged frozen surroundings, no online authority."""
import sys,json
from pathlib import Path
import numpy as np
from scipy.spatial.transform import Rotation
from r01_shadow import Static

def audit(p):
    s=Static(p/'actual.xml')
    with (p/'evaluation/trace.jsonl').open() as f:
        trace=[json.loads(next(f)) for _ in range(263)]
    with (p/'control/audit.jsonl').open() as f:
        op=[json.loads(next(f)) for _ in range(11)][-1]
    assert op['start']==263 and op['end']==317 and trace[-1]['step']==263
    state=np.array(trace[-1]['state'][1:s.m.nq+1])
    s.reset(state)
    target=(np.array(op['cmd']['xyz']),Rotation.from_quat(op['cmd']['quat']))
    q0=state[:7]
    qr=np.array(trace[9]['state'][1:8])
    q,mm,rad=s.ik(qr,target)
    def check(points):
        hits=[];count=0;low=np.inf;high=-np.inf
        for a,b in zip(points,points[1:]):
            n=int(np.ceil(np.max(abs(a-b))/.005))
            for u in np.linspace(0,1,n+1):
                v=(1-u)*a+u*b
                hit=s.hits(v)
                if hit:hits.append((count,hit))
                z=s.fk(v)[0][2]
                low=min(z,low);high=max(z,high);count+=1
        return dict(samples=count,tcp_z_m=[low,high],first_hits=hits[:3],hit_samples=len(hits))
    return dict(run=p.name,start=263,cmd=op['cmd'],q0=q0.tolist(),q=q.tolist(),error_mm=mm,error_rad=rad,
        straight_joint=check([q0,q]),via_prior=check([q0,qr,q]),
        scope='Discrete joint interpolation <=0.005 rad, actual.xml post-263 frozen. No continuous, dynamic or OSC guarantee. Not Agent input.')
if __name__=='__main__':print(json.dumps(audit(Path(sys.argv[1])),indent=2))
