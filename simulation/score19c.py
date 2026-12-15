from pathlib import Path
from collections import defaultdict,Counter
import json,sys
C=Path('../../v19c')
def metric(rs):
 groups=defaultdict(list)
 for r in rs:groups[r['state']].append(r)
 return dict(correct=sum(r['ans']==r['pred'] for r in rs),n=len(rs),all_per_state=sum(all(r['pred']==r['ans'] for r in g) for g in groups.values()),states=len(groups),ABC=[sum(r['pred']==i for r in rs) for i in range(3)],raw_correct=sum(r['raw']=='ABC'[r['ans']] for r in rs))
for mode in sys.argv[1:] or ('name','bind','wide'):
 group=defaultdict(list)
 for f in [C/(mode+'.jsonl'),C/(mode+'.mask')]:
  if not f.exists():continue
  for line in f.open():
   r=json.loads(line);group[r['step'],r['split'],r['kind']].append(r)
 for k,g in group.items():
  print(mode,*k,*metric(g).values())
 for s in [0,16]:
  a=group[s,'transfer','default'];b=group[s,'transfer','reverse']
  if len(a)==len(b)>0:
   assert all(x['state']==y['state'] and x['ans']!=y['ans'] for x,y in zip(a,b))
   print(mode,s,'option-consistent',sum(x['pred']!=y['pred'] for x,y in zip(a,b)),len(a))
