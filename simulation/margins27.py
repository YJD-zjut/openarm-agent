"""Exploratory raw letter vs physical-side sensitivity. Not a new policy."""
import json,statistics,hashlib
from pathlib import Path
r=Path('runs')
p={i:hashlib.sha256((r/f'cross14/{i}/far.png').read_bytes()).hexdigest() for i in [*range(2502,2518),*range(3200,3216)]}
print('unique far PNG',len(set(p.values())))
for m in ('base','paired','cross','swap'):
 rows=list(map(json.loads,(r/(m+'.jsonl')).read_text().splitlines()))
 v={(x['i'],x['g'],x['rev']):x['logits'][0]-x['logits'][1] for x in rows}
 a=[[v[i,0,j]-v[i,1,j] for i in range(3200,3216)] for j in range(2)]
 print(m,'same joint letter',sum(l*h>0 for l,h in zip(*a)),'median abs difference',*[round(statistics.median(map(abs,g)),4) for g in a],'ties',sum(x==0 for g in a for x in g))
