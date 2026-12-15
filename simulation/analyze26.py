"""Audit after simulation only. Run in simulation, optional root for score files."""
import sys,json,itertools,collections,hashlib
from pathlib import Path
import numpy as np
D=Path(sys.argv[1]) if len(sys.argv)>1 else Path('../..')
def read(p):return json.loads(p.read_text())
def load(i):
 source=D/('dev2.jsonl' if i==3100 else str(i)+'.jsonl')
 scores=list(map(json.loads,source.read_text().splitlines()))
 assert len(scores)==8
 hashes=set()
 for r in scores:
  a=read(Path('runs')/(r['key']+'.json'))
  p=Path('runs')/a['run']
  t=(p/'evaluation/trace.jsonl').read_bytes().splitlines()
  assert len(t)==r['steps'] and len(t)>=10
  z=np.load(p/'0.npz')
  h=hashlib.sha256(b''.join(t[:10]))
  for k in sorted(z.files):h.update(z[k].tobytes())
  hashes.add(h.hexdigest())
  r['i']=i
  _,mu,d,*mode=r['key'].split('_')
  r['mu']=float(mu);r['arm']=d+(mode or ['std'])[0]
  assert read(p/'evaluation/material.json')[1]==r['mu']
  if r['arm']=='45low' and (p/'5.npz').exists():
   h=np.load(p/'5.npz')['history']
   if len(h)>=12:r['disp']=1000*(h[11,0]-h[0,0])
 assert len(hashes)==1
 return scores
def summary(rows):
 return len(rows),sum(r['ok'] for r in rows),sum(r['steps'] for r in rows),round(sum(r['sec'] for r in rows),3)
dev=load(3100)
print('dev',summary(dev))
rows=sum([load(i) for i in range(3101,3107)],[])
print('matched initial logs 7/7; eval',summary(rows))
arms=sorted({r['arm'] for r in rows})
groups={}
for mu in (.12,.8):
 for arm in arms:
  g=[r for r in rows if r['mu']==mu and r['arm']==arm]
  assert len(g)==6
  print(mu,arm,summary(g),'dx',[round(r['dx'],1) for r in g],'rot',[round(r['rot'],1) for r in g])
  for r in g:groups.setdefault((r['i'],mu),{})[arm]=r
for arm in arms:print(arm,summary([r for r in rows if r['arm']==arm]))
print('possible',sum(any(r['ok'] for r in g.values()) for g in groups.values()))
for i,g in groups.items():print(i,[k for k,r in g.items() if r['ok']])
print('unobservable regime best',sum(max(sum(groups[i,m][arm]['ok'] for m in (.12,.8)) for arm in arms) for i in range(3101,3107)))
print('if known friction',sum(max(sum(groups[i,m][arm]['ok'] for i in range(3101,3107)) for arm in arms) for m in (.12,.8)))
ref={r['mu']:r['disp'] for r in dev if 'disp' in r}
print('development',ref)
a=[r for r in rows if 'disp' in r]
for unit in (0,1):
 def q(x):return round(x) if unit else x
 l,h=q(ref[.12]),q(ref[.8])
 def pred(x):
  z=q(x)-(l+h)/2
  return None if z*(h-l)==0 else .8 if z*(h-l)>0 else .12
 print('quant',unit,len(a),sum(pred(r['disp'])==r['mu'] for r in a),sum(pred(r['disp']) is None for r in a),[round(r['disp'],4) for r in a])
print('failures',collections.Counter(r['status'] for r in rows))
