"""Offline evaluator replay and counterexamples; no model or simulation step."""
from copy import deepcopy
from pathlib import Path
from r01_a11_score import evidence,assess,extension
p=Path('runs/5ea0ab19634d4fcf8cc45fe383fcaa34')
rows=evidence(p/'evaluation',92)
start=next(i for i,r in enumerate(rows) if r['terminal'] and r['key'][0]=='init')
h=rows[start:];base,tail=h[:-126],h[-126:]
assert assess(base,'19')['reason']=='eligible'
assert extension(base[-1],tail,'19')=='short_hold'
for mode in ('supported','no_contact','no_clearance','no_comotion'):
 x=deepcopy(base)
 if mode=='supported':x[-1]['objects']['19']['links']=['synthetic']
 if mode=='no_contact':x[-1]['facts']['opposed_recent']=False
 if mode=='no_clearance':x[-1]['objects']['19']['clearance']=0
 if mode=='no_comotion':
  for row in x:row['action']='not_carry'
 verdict=assess(x,'19')['reason'];assert verdict!='eligible';print(mode,verdict)
print('B9 archived score reproduced; synthetic failures rejected')
