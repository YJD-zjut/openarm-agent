"""Audit crossed decisions and compare with explicit identity equality in closed set."""
from pathlib import Path
import json
C=Path('../../v19c')
def read(m):return list(map(json.loads,(C/(m+'.jsonl')).read_text().splitlines()))
def select(m,s,k):
 return [r for r in read(m) if r['split']=='transfer' and r['step']==s and r['kind']==k]
for mode in ['name','bind','wide']:
 assert len(read(mode))==(44 if mode=='name' else 88)
 for s in [0,16]:
  d=select(mode,s,'default');rev=select(mode,s,'reverse')
  fresh=select(mode,s,'fresh');blank=select(mode,s,'blank')
  assert all(x['q']==y['q'] for x,y in zip(fresh,blank,strict=True))
  print(mode,s,'both_orders',sum(x['pred']==x['ans'] and y['pred']==y['ans'] for x,y in zip(d,rev,strict=True)),'correct_fresh_and_abstain',sum(x['pred']==x['ans'] and y['pred']==2 for x,y in zip(fresh,blank,strict=True)))
  if mode=='name':continue
  print('state default reversed_semantics fresh blank')
  for i in range(0,10,2):
   print(d[i]['state'][:7],*[ ''.join('YNU'[1-x['pred'] if rs is rev else x['pred']] for x in rs[i:i+2]) for rs in (d,rev,fresh,blank)])
  for order in ('default','reverse'):
   names={x['state']:x['pred']^(order=='reverse') for x in select('name',s,order)}
   print('two-product equality',order,sum((names[x['state']]!=int('cream cheese' in x['q']))==x['ans'] for x in d),len(d))
for k in ('default','reverse','fresh','blank'):
 for a,b in zip(select('wide',0,k),select('bind',0,k),strict=True):assert a['logits']==b['logits']
