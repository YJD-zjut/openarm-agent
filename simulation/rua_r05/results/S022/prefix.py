"""Post-hoc, independent task effect at actual receipt boundaries. No online input."""
import json,sys
from pathlib import Path
from rua_r05.placement_windows import partition,placement
from rua_r05.signal_history import check,one

def audit(root):
    e=list(map(json.loads,one(root.glob('?'*32+'.jsonl')).open()))
    rows=list(map(json.loads,(root/'evaluation/a11.jsonl').open()))
    k=one(i for i,t in enumerate(e) if t['kind']=='research_followup')
    before,after=partition(rows,e[:k],e[k:])
    out=[]
    for i,t in enumerate(e):
        if i<=k or t['kind']!='dispatch': continue
        n=next(a['turn'] for a in reversed(e[:i]) if a['kind']=='preflight')
        ends=[j for j,r in enumerate(after) if r['key'][0]==t['execution']]
        check(ends,'no samples')
        w=after[:max(ends)+1]
        out.append(dict(turn=n,execution=t['execution'],**placement(w,21)))
    return out
if __name__=='__main__':print(json.dumps(audit(Path(sys.argv[1])),indent=2))
