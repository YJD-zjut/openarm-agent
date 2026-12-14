"""Offline only. No truth fields in requests. Costs charge reusable prefix in each arm."""
from glance18n import data
from pathlib import Path
from collections import Counter
import numpy as np,json,hashlib
D=Path('../../v18o');R=Path('runs')
def read(p):return json.loads(p.read_text())
def lines(p):return [json.loads(l) for l in p.read_text().splitlines()]
def run(m,k):return R/read(R/(m+'18f')/k/'run.json')['run']
def check(k):
 p=run('OA',k);r=read(p/'1.request.json')
 return lines(p/'evaluation/trace.jsonl')[:10],r['messages'][-1]['content']
def held(a,g):
 z=a['track'][g['steps']-14:g['steps']-9]
 assert len(z)==5
 common=set.intersection(*[set(v['gripped']) for v in z])
 return [n for n in z[0]['rise'] if n+'_main' in common and all(x['rise'][n]>50 for x in z)]
def cost(req):
 return [sum(r['usage']['total_tokens'] for r in req),round(sum(r['s'] for r in req),3),len(req)]
def score(a):
 k,m=a['key'],a['mode'];p=run(m,k);assert p.name==a['run']
 e=read(p/'events.json');hist=read(p/'history.json')
 assert e['termination']!='exception',e.get('exception')
 req=e['requests'];extra=[];rev=None
 if m!='OA':
  fork=read(R/(m+'18f')/k/'fork.json');i=fork['turn']+1
  orig=read(run('OA',k)/'events.json')['requests']
  assert all(not r['usage'] for r in req[:i])
  req=orig[:i]+req[i:]
  z=read(D/(m+k+'.received.json'))
  rev=fork['review'];extra=[dict(usage=z['response']['usage'],s=z['s'])]
 assert all(r['usage'] for r in req)
 lifts=[held(a,v) for v in a['actions'] if v['tool']=='execute_grasp_attempt']
 target={'B':'bbq_sauce_1','P':'chocolate_pudding_1'}[k[0]]
 wrong=any(n!=target for group in lifts for n in group)
 strict=bool(a['actions'] and a['actions'][-1].get('placed') and not wrong)
 names=[c['tool'] for c in e['calls']]
 return dict(mode=m,key=k,trajectory=p.name,review=rev,lifts=lifts,first_correct=bool(lifts and lifts[0]==[target]),wrong_lift=wrong,steps=a['steps'],predicate=a['official'],complete=strict,cost=cost(req+extra),extra=cost(extra),actual=cost([r for r in e['requests'] if r['usage']]+extra),wall=e['wall_s'],termination=e['termination'],tools=names,answer=hist[-1]['content'] if hist[-1]['role']=='assistant' else None)
if __name__=='__main__':
 for j in '12':
  x,y=check('P'+j),check('B'+j)
  assert x==y
  print('initial equality',j,hashlib.sha256(json.dumps(x).encode()).hexdigest())
 rows=[score(a) for a in data(D/'evaluation')]
 for x in rows:print(*(x[k] for k in ('mode','key','review','lifts','steps','predicate','complete','cost','termination')))
 for m in ['OA','OB','OC']:
  g=[x for x in rows if x['mode']==m]
  print(m,len(g),*[sum(x[k] for x in g) for k in ('first_correct','wrong_lift','predicate','complete','steps')],np.sum([x['cost'] for x in g],axis=0))
 print('actual',np.sum([x['actual'] for x in rows],axis=0))
 (D/'summary.jsonl').write_text(''.join(json.dumps(x,ensure_ascii=False)+'\n' for x in rows))
