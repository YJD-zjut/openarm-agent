"""Read-only G strength and counterexample checks."""
import gzip,json
import numpy as np
from r03g_time import check,root,events,trace
from r03d_place_score import SIDE
from r03g_effect import audit

def rows(t):
    return list(map(json.loads,gzip.open(root/t/'a11.jsonl.gz')))

def carry():
    result={}
    for t in ('GS07','GS08','GS18','GS19'):
        assert trace(t)[:100]==trace('GS06')[:100]
        log=events(t)
        p,=[e['report'] for e in log if e['kind']=='payload_check']
        assert p['clear']==(t=='GS18')
        assert len(trace(t))==(105 if p['clear'] else 100)
        result[t]=dict(clear=p['clear'],initial=p['rows'][0],end=p['rows'][-1])
    last=rows('GS18')
    a=next(i for i,v in enumerate(last) if v['terminal'] and abs(v['time']-5)<1e-8)
    seg=last[a:]
    assert all(not x['objects']['19']['links'] and {SIDE[g] for g,j,ok in x['fingers'] if ok and j==19}=={0,1} for x in seg)
    def delta(f):return ((np.array(f(seg[-1]))-f(seg[0]))*1000).tolist()
    result['GS18'].update(object_mm=delta(lambda v:v['objects']['19']['xyz']),tcp_mm=delta(lambda v:v['tcp']),
        relative_change_mm=delta(lambda v:v['objects']['19']['rel']),n=len(seg))
    return result

def clocks():
    q=check('GS16')
    s=events('GS17')
    assert trace('GS17')==trace('GS15')
    assert [a['result'] for a in s if a['kind']=='g_outcome']==['read']
    assert [a['candidate']['call'][1] for a in s if a['kind']=='g_delivery']==['observe']
    return dict(GS16=q,GS17=dict(steps=len(trace('GS17')),action='observe',matches='GS15'))

if __name__=='__main__':
    if not __debug__:raise RuntimeError()
    print(json.dumps(dict(routes=carry(),clocks=clocks()),indent=2,allow_nan=False))
