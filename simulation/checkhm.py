from h2audit import *
import sys
def retrieve(m,k):
 p=R/read(R/(m+'18f')/k/'run.json')['run']
 calls=read(p/'events.json')['calls']
 end=next(c['result'] for c in calls if c['tool']=='place_on_support')
 t=(p/'evaluation/trace.jsonl').read_bytes().splitlines()[:end['after']['steps']]
 assert len(t)==end['after']['steps']
 return p,t,end
for k in ('P7','J7','J8','P8'):
 p,t,z=retrieve('QA',k)
 for m in sys.argv[1:]:
  if k=='P8' and m in ('TN','TF'):continue
  v,u,w=retrieve(m,k)
  n=z['before']['steps']
  assert u[:n]==t[:n] and w['before']==z['before'],(m,k)
  if m in ('TC','TS'):
   assert t==u and all(z[x]==w[x] for x in ['after','status','reason']),(m,k)
  if m!='TC':
   rows=list(map(json.loads,(v/(v.name+'.jsonl')).read_text().splitlines()))
   assert sum(r['kind']=='experience' for r in rows)==2
  route=read(v/'route.jsonl')
  print(k,m,n,len(u),len(route['via']),w['status'],w['reason'],read(v/'estimate.json') if (v/'estimate.json').exists() else '-')
