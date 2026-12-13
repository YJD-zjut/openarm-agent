"""Recheck balance and trace pairing without contacting model or simulator."""
from pathlib import Path
from collections import defaultdict
import json

def audit(root):
    for name, n in [('decisions14',320),('cross14/model',192),('verify14',144)]:
        rows = list(map(json.loads,(root/name/'log.jsonl').read_text().splitlines()))
        assert len(rows)==n
    jobs=json.loads((root/'verify14/freeze.json').read_text())['jobs']
    assert len(set(map(tuple,jobs)))==144
    pairs=defaultdict(list)
    for j,(i,c,t,r,v) in enumerate(jobs):
        q=json.loads((root/f'verify14/{j}.request.json').read_text())
        assert len(q['messages'])==1 and q['temperature']==0
        parts=q['messages'][0]['content']
        assert len(parts)==3+v
        if t:
            pairs[i,c,r,v].append(parts[:-1])
    assert len(pairs)==64 and all(len(x)==2 and x[0]==x[1] for x in pairs.values())
    results=defaultdict(list)
    for x in json.loads((root/'verify14/pairs.json').read_text()):
        results[x['arm'],x['i'],x['c']].append(x['truth'])
    assert len(results)==9*16 and all(sorted(x)==[False,True] for x in results.values())
    print('paired image, balance and count checks passed')

if __name__=='__main__':
    audit(Path('runs'))
