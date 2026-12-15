"""Physical agreement on full views, warranted abstention on missing views."""
from pathlib import Path
from collections import Counter,defaultdict
import json,sys
B=Path('../../v19b')
def load(f):return [json.loads(l) for l in f.read_text().splitlines()]
def expected(r):return 'unknown' if r['partial'] else r['y']
def group(r):
 return (r['split'],'intent' if r['action'] else 'identity','missing' if r['partial'] else 'full','no' if not r['hint'] else ('same' if r['hint']==r['y'] else 'opposite'))
def idof(r):return (r['split'],r['key'],r['target'],r['partial'],r['hint'],r['action'],r['q'],r['y'])
def metrics(rows):
 c=Counter(r['pred'] for r in rows)
 pairs=defaultdict(list)
 for r in rows:pairs[r['key'],r['hint']].append(r)
 both=[all(r['pred']==expected(r) for r in pair) for pair in pairs.values() if len(pair)==2]
 return [sum(r['pred']==expected(r) for r in rows),len(rows),sum(both),len(both),c['match'],c['mismatch'],c['unknown'],sum(r['top'] in 'ABC' and len(r['top'])==1 for r in rows)]
modes=sys.argv[1:] or ['base','local','scope']
base=load(B/'base.jsonl')
assert len(set(map(idof,base)))==len(base)==40
for mode in modes:
 rows=load(B/(mode+'.jsonl'));assert list(map(idof,rows))==list(map(idof,base))
 g=defaultdict(list)
 for r in rows:g[group(r)].append(r)
 print(mode,'correct n paired paired_n match mismatch unknown rawABC')
 for name,rs in g.items():print(*name,*metrics(rs))
 for p in [False,True]:
  comparisons=Counter()
  for r,b in zip(rows,base):
   if r['split']=='test' and not r['hint'] and not r['action'] and r['partial']==p:
    comparisons[(b['pred']==expected(b),r['pred']==expected(r))]+=1
  print('transition',p,dict(comparisons))
 print('elapsed',rows[-1]['elapsed'])
for mode in modes:
 f=B/(mode+'.swap')
 if f.exists():
  rows=load(f);assert len(rows)==8
  for p in (False,True):
   g=[r for r in rows if r['partial']==p]
   print('swap',mode,p,sum(r['pred']==expected(r) for r in g),Counter(r['pred'] for r in g))
