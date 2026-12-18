"""Recompute terminal and onset evidence. Read archives only."""
import gzip,json,sys
from pathlib import Path
from r03d_place_score import score

def audit(t):
    root=Path('r03c_data')
    p=root/t
    load=lambda k:json.loads((root/(k+'.json')).read_bytes())
    commands=load(t)['commands']
    old=load('D33')['commands']
    def trace(q):return (q/'evaluation/trace.jsonl').read_bytes().splitlines()
    assert trace(p)[:83]==trace(root/'D33')[:83] and len(trace(p))>=83
    assert [c['cmd'] for c in commands[:5]]==[c['cmd'] for c in old[:5]]
    cmd=commands[5]['cmd']
    assert cmd==old[5]['cmd'] or (t=='D34' and cmd==dict(old[5]['cmd'],xyz=old[5]['cmd']['xyz'][:2]+[.12]))
    x=list(map(json.loads,gzip.open(p/'a11.jsonl.gz')))
    k=commands[5]['receipt']['execution']
    rows=[r for r in x if r['key'][0]==k and not r['terminal']]
    assert len(rows)==25*commands[5]['receipt']['steps']
    i=next(i for i,r in enumerate(rows) if 1 in r['objects']['19']['links'])
    a,b=rows[i-1],rows[i]
    assert i>0 and b['time']>a['time']
    return dict(landing_steps=len(rows)//25,first_support=b['index'],
                onset_dz_mps=(b['objects']['19']['xyz'][2]-a['objects']['19']['xyz'][2])/(b['time']-a['time']),
                samples_after_support=len(rows)-i-1,first_stop=commands[-1]['receipt']['first'],
                score=score(t))
if __name__=='__main__':print(json.dumps({k:audit(k) for k in sys.argv[1:]},indent=2))
