"""Offline OSC delivery diagnostic. Signed joint margins from compiled limits, not a new stop rule."""
import json,sys
import numpy as np
from pathlib import Path
from r01_shadow import Static
from rua_r06.reconcile import lines

def calc(p):
    events=lines(next(p.glob('?'*32+'.jsonl')))
    assert events[-1]['kind']=='end'
    s=Static(p/'actual.xml')
    trace=lines(p/'evaluation/trace.jsonl')
    assert [r['step'] for r in trace]==list(range(1,len(trace)+1))
    q=np.asarray([r['state'][1:8] for r in trace])
    assert [s.m.joint(i).name for i in range(7)]==['robot0_joint'+str(i+1) for i in range(7)]
    margin=np.minimum(s.hi-q,q-s.lo)
    records=[]
    for a in lines(p/'control/audit.jsonl'):
        if not a['cmd'] or 'xyz' not in a['cmd']:continue
        k=a['receipt']['execution']
        match=[x['result'] for x in events if x['kind']=='receipt' and x['result'].get('execution')==k]
        if not match:continue
        r,=match
        i,j=a['start'],a['end']
        if j<=i:continue
        t,u=np.unravel_index(margin[i:j].argmin(),margin[i:j].shape)
        records.append(dict(id=k,start=i,end=j,goal=a['cmd']['xyz'],status=r['status'],reason=r.get('reason'),
             residual=r.get('target_minus_actual_world_m'),joint=int(u+1),closest_step=int(i+t+1),
             min_margin_rad=float(margin[i+t,u]),joint4_end_rad=float(q[j-1,3]),
             q4_above_max_samples=int((q[i:j,3]>s.hi[3]).sum())))
    return dict(run=p.name,joint4_max_rad=float(s.hi[3]),moves=records,
                caveat='Per control step, not substeps. Simulated soft limits; coincidence does not identify the sole cause.')
if __name__=='__main__':print(json.dumps(calc(Path(sys.argv[1])),indent=2,allow_nan=False))
