"""Read-only F-S04/F-S05 review. No controller or model calls."""
from r03f_evidence import root,events
from r03f_score import measure
from r03d_place_score import score,SIDE
from r03f_branch_score import check as branch
from r03f_suffix_score import check as suffix
from collections import Counter
import json,gzip

def trace(t):
    return (root/t/'evaluation/trace.jsonl').read_bytes().splitlines()

def timing():
    baseline=trace('FS46')
    move=[e['cmd'] for e in events('FS46') if e['kind']=='dispatch'][-1]
    out={}
    for t,delay,status in zip(('FS51','FS52','FS53','FS54'),(0,12,24,None),
                               ('motion_completed','motion_completed','cancelled','absent')):
        log=events(t)
        assert not log[-1]['locked'] and not log[-1]['unknown']
        cmds=[e['cmd'] for e in log if e['kind']=='dispatch'][7:]
        arrivals=[e['step'] for e in log if e['kind']=='transfer_arrival']
        uses=[e['step'] for e in log if e['kind']=='consume_candidate']
        assert arrivals==([] if delay is None else [98+delay])
        assert uses==(arrivals if status=='motion_completed' else [])
        assert [e['status'] for e in log if e['kind']=='transfer_outcome']==[status]
        assert [c for c in cmds if 'hold_steps' not in c]==[move]*len(uses)
        assert [c['hold_steps'] for c in cmds if 'hold_steps' in c]==[12]*((24 if delay is None else delay)//12)
        hist=trace(t)
        assert hist[:98]==baseline[:98]
        assert len(hist)==(uses[0]+11 if uses else 122)
        check=score(t)
        assert check['releases']==0
        rows=list(map(json.loads,gzip.open(root/t/'a11.jsonl.gz')))
        start=next(i for i,r in enumerate(rows) if r['terminal'] and abs(r['time']-4.9)<1e-8)
        samples=rows[start:]
        def x(r):return r['objects']['19']['xyz'][0]*1000
        def at(k):return next(r for r in samples if abs(r['time']-k*.05)<1e-8)
        air=[r for r in samples if not r['objects']['19']['links'] and
             {SIDE[a] for a,j,ok in r['fingers'] if ok and j==19}=={0,1}]
        out[t]=dict(status=status,consume=uses,steps=len(hist),n=len(samples),opposed_air=len(air),
                    dx109_mm=x(at(109))-x(samples[0]),dx_end_mm=x(samples[-1])-x(samples[0]),
                    clearance_min_mm=min(r['objects']['19']['clearance'] for r in samples)*1000)
    assert trace('FS51')==baseline
    assert trace('FS52')[:110]==trace('FS53')[:110]
    assert trace('FS53')==trace('FS54')
    return out

def review():
    groups={}
    for task,ids in [('hold',[6,7]),('place',[8,9,33,34,35,36,38,39,41,42,45,46])]:
        records=[]
        for n in ids:
            r=measure('FS%02d'%n)
            assert r['agency']=='free'
            records.append({k:r[k] for k in ('trial','scene','requests','steps','registered','termination','physical')}|{'tokens':r['cost']['tokens']})
        groups[task]=dict(counts=dict(Counter(str(r['registered']) for r in records)),
            totals={k:sum(r[k] for r in records) for k in ('requests','steps','tokens')},rows=records)
    groups['conditional']={k:suffix(k) for k in ('FS16','FS17','FS24')}
    groups['conditional'].update({k:branch(k) for k in ('FS37','FS47')})
    return groups

if __name__=='__main__':
    if not __debug__:raise RuntimeError('assertions required')
    print(json.dumps(dict(timing=timing(),tasks=review()),indent=2,allow_nan=False))
