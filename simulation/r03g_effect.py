"""Post hoc Panda audit; load rows are privileged, never an action input."""
import gzip,json,sys,hashlib
import numpy as np
from r03f_alignment import pair,channels
from r03f_evidence import root,events
from r01_a11_score import SIDE
from r03d_place_score import score

def audit(tag):
    log=events(tag)
    d=root/tag
    f='evaluation/loads.jsonl.gz'
    assert hashlib.sha256((d/f).read_bytes()).hexdigest()==json.loads((d/'files.json').read_bytes())[f]
    def rows(path):
        with gzip.open(d/path) as src:yield from map(json.loads,src)
    series={}
    for a,b in zip((r for r in rows('a11.jsonl.gz') if not r['terminal']),rows(f),strict=True):
        pair(a,b)
        if a['action'] not in ('carry','release'):continue
        obj=a['objects']['19']
        both={SIDE[g] for g,j,ok in a['fingers'] if ok and j==19}=={0,1}
        v=channels(b,[0,0,1]).tolist()
        assert v==b['solve_z_N']
        series.setdefault(a['key'][0],[]).append(dict(sample=a['index'],t=a['time'],both=both,
            linked=1 in obj['links'],gap_mm=1000*obj['clearance'],hand_N=v[0],table_N=v[1],
            vz_mm_s=1000*b['pre_vz'],error=a['error'],action=a['action']))
    def summarize(s):
        def first(test):return next((x for x in s if test(x)),None)
        return dict(count=len(s),first=s[0],last=s[-1],first_zero=first(lambda x:x['table_N']==0),
                    first_detach=first(lambda x:not x['linked']),both_count=sum(x['both'] for x in s),
                    error=first(lambda x:x['error']),min_gap_mm=min(x['gap_mm'] for x in s))
    if any(e['kind']=='isolated' for e in log):
        assert not any(e['kind']=='dispatch' for e in log[next(i for i,e in enumerate(log) if e['kind']=='isolated'):])
    return dict(placement=score(tag),segments=[summarize(s) for s in series.values()])

if __name__=='__main__':
    if not __debug__:raise RuntimeError('checks required')
    for t in sys.argv[1:]:
        r=audit(t)
        print(t,r['placement'],[(s['first']['action'],s['both_count'],s['count'],(s['first_zero'] or {}).get('sample')) for s in r['segments']])
        (root/(t+'-effect.json')).write_text(json.dumps(r,indent=2,allow_nan=False))
