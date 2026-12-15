"""Post-hoc phase localization from command-boundary logs."""
from h2audit import *
import numpy as np
for l in open('../../eval.log'):
 if not l.startswith('MROW '):continue
 r=json.loads(l[5:]);p=R/r['run']
 calls=read(p/'events.json')['calls']
 plan=read(p/'route.jsonl')
 begin=r['actions'][0]['steps']
 parts=[]
 for a in sorted(p.glob('*.npz'),key=lambda f:int(f.stem)):
  with np.load(a) as d:
   if int(d['steps'])>begin:parts.append([int(d['steps']),str(d['error'])])
 tr=r['track']
 def moved(j):return float(1000*np.linalg.norm(np.array(tr[-1]['xyz'][j:j+3])-tr[0]['xyz'][j:j+3]))
 print(json.dumps(dict(mode=r['mode'],case=r['key'],commands=parts,opening_start=1+begin+r['actions'][-1]['open_index'],steps=r['steps'],basket_mm=moved(3),max_other_rise=max(x['other_up'] for x in tr),tool_s=sum(c['s'] for c in calls),official=r['official'],strict=r['actions'][-1]['placed'])))
