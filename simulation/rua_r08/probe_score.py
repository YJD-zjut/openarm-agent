"""Compare measured prefix and terminal effects, not projected controller success."""
import json,sys,math
from pathlib import Path
import numpy as np
from scipy.spatial.transform import Rotation
from r01_shadow import Static
from rua_r06.reconcile import lines
from rua_r05.exchanges import panda

def audit(p,source):
    trace='evaluation/trace.jsonl'
    ops=lines(p/'control/audit.jsonl')
    logs=lines(next(p.glob('?'*32+'.jsonl')))
    assert logs[-1]['kind']=='end' and not logs[-1]['unknown']
    panda(logs,ops)
    match,=[e for e in logs if e['kind']=='matched_prefix']
    n0=match['steps']
    index={263:10,317:11}[n0]
    assert len(ops)>index and ops[index]['start']==n0
    assert (p/'actual.xml').read_bytes()==(source/'actual.xml').read_bytes()
    assert (p/trace).read_bytes().splitlines()[:n0]==(source/trace).read_bytes().splitlines()[:n0]
    a=lines(source/'control/audit.jsonl')[10]
    k=Static(p/'actual.xml')
    t=lines(p/trace)
    target=a['cmd']
    rows=lines(p/'evaluation/a11.jsonl')
    j=next(i for i,r in enumerate(rows) if r['key'][0]==ops[index]['receipt']['execution'])
    out=[]
    for op in ops[index:]:
        n=op['end']
        pose=t[n-1]['state'][1:k.m.nq+1]
        k.reset(pose)
        xyz,rot=k.fk(pose[:7])
        q4=[r['state'][4] for r in t[op['start']:n]]
        key=op['receipt']['execution']
        r,=[x['result'] for x in logs if x['kind']=='receipt' and x['result'].get('execution')==key]
        out.append(dict(end=n,cmd=op['cmd'],status=r['status'],reason=r.get('reason'),
          achieved_xyz=xyz.tolist(),q4_end=q4[-1],q4_above=int(sum(x>k.hi[3] for x in q4)),
          distance_original_mm=math.dist(xyz,target['xyz'])*1000,
          angle_original_rad=(rot*Rotation.from_quat(target['quat']).inv()).magnitude()))
    return dict(run=p.name,parent=source.name,prefix=n0,steps=ops[-1]['end']-n0,
      original_goal_dispatched=ops[-1]['cmd']==target,segments=out,
      max_object_shift_mm={b:max(math.dist(x['objects'][b]['xyz'],rows[j-1]['objects'][b]['xyz']) for x in rows[j:])*1000 for b in ('19','21')},
      hand_contact_samples=sum(bool(x['fingers']) for x in rows[j:]))
if __name__=='__main__':print(json.dumps(audit(*map(Path,sys.argv[1:])),indent=2,allow_nan=False))
