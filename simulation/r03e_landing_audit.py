"""Recompute ES11-16 with original trace and action comparisons. No control access."""
import json,gzip,math
from pathlib import Path
from r03d_place_score import score

root=Path('r03c_data')
def trace(tag):
    return (root/tag/'evaluation/trace.jsonl').read_bytes().splitlines()

def audit(n):
    t='ES'+str(n)
    parent='ES09' if n in (11,13) else 'ES10'
    def summary(tag):return json.loads((root/(tag+'.json')).read_bytes())
    base=summary(parent)['commands']
    run=summary(t)
    commands=run['commands']
    assert not run['requests'] and len(trace(t))==run['steps']
    assert trace(t)[:len(trace(parent))]==trace(parent)
    assert [c['cmd'] for c in commands[:len(base)]]==[c['cmd'] for c in base]
    descend=commands[len(base)]
    assert descend['cmd']['until_support'] and descend['cmd']['xyz'][:2]==base[-1]['cmd']['xyz'][:2]
    assert math.isclose(descend['cmd']['xyz'][2],base[-3]['cmd']['xyz'][2]-(.003 if n==16 else 0))
    rows=list(map(json.loads,gzip.open(root/t/'a11.jsonl.gz')))
    assert sum(not r['terminal'] for r in rows)==run['steps']*25
    landing=[r for r in rows if r['key'][0]==descend['receipt']['execution']]
    assert len(landing)==25*descend['receipt']['steps']+1
    obj=lambda r:r['objects']['19']
    k=next((i for i,r in enumerate(landing) if obj(r)['links']),None)
    if k is not None:
        assert k>0
        a,b=landing[k-1:k+1]
        speed=(obj(b)['xyz'][2]-obj(a)['xyz'][2])/(b['time']-a['time'])
    bad=next((r for r in rows if r['error']),None)
    last=commands[-1]['receipt']
    end=json.loads(next((root/t).glob('?'*32+'.jsonl')).read_bytes().splitlines()[-1])
    assert end['kind']=='end' and end['unknown']==(bad is not None)
    if bad:
        assert end['locked'] and last['status']=='unknown' and last['first']['sample']==bad['index']
        assert bad['error']=='release support lost' and not obj(bad)['links']
    if n in (14,15):
        assert trace(t)[:98]==trace('ES14')[:98]
        assert commands[-1]['cmd']['hold_steps']==12
    return dict(parent=parent,prefix_steps=len(trace(parent)),steps=run['steps'],
        landing_steps=descend['receipt']['steps'],first_contact_dz_m_s=None if k is None else speed,
        end_descent_tcp=landing[-1]['tcp'],end_descent_gap=obj(landing[-1])['clearance'],
        next_cmd=commands[len(base)+1]['cmd'],end_tcp=rows[-1]['tcp'],stop=last['first'],
        first_error_gap=None if not bad else obj(bad)['clearance'],score=score(t))

if __name__=='__main__':
    if not __debug__:raise RuntimeError('assertions required')
    print(json.dumps({'ES'+str(i):audit(i) for i in range(11,17)},indent=2))
