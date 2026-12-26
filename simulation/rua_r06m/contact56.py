"""Offline independent geometry and chronology. No policy imports or simulator."""
from pathlib import Path
import json,os
import numpy as np
from .cue_audit import check

out=Path(os.environ['R04_OUTPUT'])
p=out.parent/'I01-R06PACK56/R06S006/b6a9134f547a4a7da2ba1ef8bed655cd'
def read(f):
    with f.open('rb') as stream:
        for l in stream:yield json.loads(l)
l=list(read(next(p.glob('?'*32+'.jsonl'))))
op,=[v for v in read(p/'control/audit.jsonl') if v['action']!='reset']
cmd,=[e for e in l if e['kind']=='dispatch']
ack,=[e for e in l if e['kind']=='unverified_ack']
key=op['receipt']['execution']
assert cmd['execution']==key==ack['execution'] and cmd['cmd']==op['cmd']
assert op['action']=='move' and op['receipt']['status']=='unknown'
assert l[-1]['locked'] and l[-1]['unknown'] and not any(x['kind'] in ('execution','dispatch','effect') for x in l[l.index(ack):])
clock=list(read(p/'clock.jsonl'))
assert not any(x['kind']=='renderer_change_after_sample' for x in clock)
actual=[x for x in read(p/'evaluation/a11.jsonl') if x['key'][0]==key]
assert len(actual)==len(op['samples'])==726
events=[]
errors=[]
trace=[]
for i,(a,s) in enumerate(zip(actual,op['samples'],strict=True)):
    k=[i//25+1,i%25+1] if i<725 else [29,26]
    assert a['index']==s[:2]==k and a['terminal']==(i==725)
    assert a['time']==s[2] and a['fingers']==s[3]
    assert abs(a['time']-actual[0]['time']-.002*i)<1e-9
    pairs=[r for r in a['pairs'] if set(r[2:4])&{14,15,16,17}]
    if not pairs:
        assert not a['fingers'] and not a['error']
        continue
    pair,=pairs
    assert pair[:4]==[74,71,19,16]
    # Native normal points from object towards finger. Reverse it for inward().
    c=np.array(pair[5])
    near,far=np.array(a['pads'])[::-1]
    ray=far-near
    distance=float((c-near)@ray/np.linalg.norm(ray))
    alignment=float(-np.array(pair[6])@ray/np.linalg.norm(ray))
    # Necessary checks only. No claim to re-create compiled finger mesh AABB.
    between=bool(0<distance<np.linalg.norm(ray))
    inward=between and alignment>0
    assert a['fingers']==[[16,19,inward]]
    assert a['error']==('unexpected contact' if inward else 'outside contact scope')
    events.append([k,[[16,'local' if inward else None]]])
    if inward: errors.append([k,'unexpected contact'])
    trace.append(dict(index=k,time=a['time'],signed_between_mm=distance*1000,cosine=alignment,
                      geom_gap_mm=pair[4]*1000,links=a['objects']['19']['links'],error=a['error']))
assert events==op['events'] and errors==op['errors']
assert op['receipt']['first']==dict(sample=trace[0]['index'],reason='unbound',part='finger',binding=None)
assert len(trace)==18 and len(errors)==13
report=dict(run=p.name,receipt=op['receipt'],ack=ack,contacts=trace,
            object_delta_mm=((np.array(actual[-1]['objects']['19']['xyz'])-actual[0]['objects']['19']['xyz'])*1000).tolist())
(out/'geometry.json').write_text(json.dumps(report,indent=2))
print('S006',len(actual),len(events),len(errors),report['object_delta_mm'],flush=True)
check('R06S005')
