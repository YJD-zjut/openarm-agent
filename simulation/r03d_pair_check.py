"""Confirm D40 branch identity against observed D37, without inferring unissued actions."""
import json,gzip
from pathlib import Path
from r01_a11_score import assess,extension

def audit(root=Path('r03c_data')):
    def trace(p):return (p/'evaluation/trace.jsonl').read_bytes().splitlines()
    ref=trace(root/'D37')
    assert len(ref)==58
    out={}
    for n,end in [(1,47),(2,58)]:
        p=root/f'D40-{n}'
        assert trace(p)[:end]==ref[:end]
        assert gzip.decompress((p/'boundary.jsonl.gz').read_bytes())==(p/'control/audit.jsonl').read_bytes()
        rows=list(map(json.loads,gzip.decompress((p/'a11.jsonl.gz').read_bytes()).splitlines()))
        assert all(not r['error'] for r in rows)
        jaw,=[r for r in rows if r['terminal'] and r['action']=='close']
        assert sum(not r['terminal'] for r in rows)==25*len(trace(p))
        d=dict(matched=end,steps=len(trace(p)),facts=jaw['facts'],contacts=len(jaw['fingers']))
        if n==1:
            assert d['steps']==59 and d['facts']['empty'] and not d['contacts']
        else:
            assert d['steps']==99 and d['facts']['opposed_recent']
            first=next(i for i,r in enumerate(rows) if r['terminal'])
            t0=max(i for i,r in enumerate(rows[:-1]) if r['terminal'])
            d['t0']=assess(rows[first:t0+1],'19')
            d['tail']=extension(rows[t0],rows[t0+1:],'19')
            assert d['t0']==json.loads((p/'evaluation/t0.json').read_bytes())
            assert d['tail']==json.loads((p/'evaluation/extension.json').read_bytes())['verdict']
        out[p.name]=d
    return out

if __name__=='__main__':print(json.dumps(audit(),indent=2))
