"""After exit only. Same commanded pose. Alternative seeds from already visited joint configurations."""
import json,sys
from pathlib import Path
import numpy as np
from scipy.spatial.transform import Rotation
from r01_shadow import Static
from rua_r06.reconcile import lines

def audit(p):
    e=lines(next(p.glob('?'*32+'.jsonl')))
    assert e[-1]['kind']=='end'
    s=Static(p/'actual.xml')
    states=np.array([x['state'][1:1+s.m.nq] for x in lines(p/'evaluation/trace.jsonl')])
    ops=lines(p/'control/audit.jsonl')
    out=[]
    for a in ops:
        if not a['cmd'] or 'xyz' not in a['cmd']:continue
        k=a['receipt']['execution']
        receipt=[x['result'] for x in e if x['kind']=='receipt' and x['result'].get('execution')==k]
        if not receipt or receipt[0].get('reason')!='endpoint_residual':continue
        t=a['start']
        s.reset(states[t-1])
        target=(np.array(a['cmd']['xyz']),Rotation.from_quat(a['cmd']['quat']))
        seeds=[]
        assert ops[0]['action']=='reset'
        for j in (t,ops[0]['end']):
            assert 1<=j<=t
            q,mm,rad=s.ik(states[j-1,:7],target)
            seeds.append(dict(seed_step=j,solution=q.tolist(),translation_mm=mm,angle_rad=rad,
                endpoint_contacts=s.hits(q)))
        out.append(dict(execution=k,cmd=a['cmd'],solves=seeds))
    return dict(run=p.name,diagnosis=out,scope='Privileged endpoint queries only. No path feasibility or control guarantees.')
if __name__=='__main__':print(json.dumps(audit(Path(sys.argv[1])),indent=2,allow_nan=False))
