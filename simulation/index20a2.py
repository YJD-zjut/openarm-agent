"""Run from a20. Audit-only labels, never imported by actor."""
from pathlib import Path as P
import json,hashlib,sys
import math
R=P('simulation/runs')
def read(p):return json.loads(p.read_text())
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def audit(f):
 a=json.loads(f.read_text().split('MROW ')[1])
 p=R/a['run']
 assert sha(p/'evaluation/trace.jsonl')==a['trace_sha']
 track=a.pop('track')
 wrong=False
 for g in a['actions']:
  if 'eligible_lift' not in g:continue
  t=track[g['steps']-14:g['steps']-9]
  assert len(t)==5 and t[-1]['step']==g['steps']
  g['held']=[n for n in t[0]['rise'] if all(n+'_main' in v['gripped'] and v['rise'][n]>50 for v in t)]
  wrong|=any(n!={'P':'chocolate_pudding_1','J':'orange_juice_1'}[a['key'][0]] for n in g['held'])
 a['strict']=bool(a['actions'] and a['actions'][-1].get('placed') and not wrong)
 return a
for k in (sys.argv[1:] if __name__=='__main__' else []):
 a=audit(P(k+'.audit'));p=R/a['run']
 e=read(p/'events.json');h=read(p/'history.json')[-1];req=e['requests']
 a.update(termination=e['termination'],answer=h.get('content') if h['role']=='assistant' else None,wall_s=e['wall_s'],requests=len(req),request_s=sum(q['s'] for q in req),tokens=sum(q['usage']['total_tokens'] for q in req))
 a.update(split='development-only/1901',source='autonomous',training_allowed=False,branches=[])
 for f in sorted(P('.').glob('X?'+k+'.audit')):
  b=audit(f);meta=read(R/(b['mode']+'18f')/k/'fork.json')
  assert meta['parent']==p.name and len(b['actions'])==1
  original=meta['choice']==meta['original']
  if original:
   assert b['actions'][0]==a['actions'][0]
   assert (p/'evaluation/trace.jsonl').read_bytes().startswith((R/b['run']/'evaluation/trace.jsonl').read_bytes())
  a['branches'].append(dict(rank=meta['rank'],original=original,preview=meta['choice'],run=b['run'],trace=b['trace_sha'],effect=b['actions'][0],source='fixed-replay'))
 if a['branches']:
  t=a['actions'][0]['turn']
  prefix=p/f'{t}.request.json'
  fixture=read(R/'cross14'/str(2000+int(k[1:]))/'source.json')
  a['input']=dict(path=str(prefix),sha256=sha(prefix),turn=t)
  assert sum(x['original'] for x in a['branches'])==1
  opts=next(g for c in reversed(e['calls']) if c['i']<=t and (g:=c['result'].get('preview',c['result']).get('options')) and any(x['preview_id']==meta['original'] for x in g))
  assert [x['preview_id'] for x in opts]==[x['preview'] for x in a['branches']]
  loc=next(c for c in e['calls'] if c['result'].get('preview',c['result']).get('options')==opts)
  if loc['tool']=='prepare_grasp_preview':
   msg=read(p/f"{loc['i']}.response.json")['choices'][0]['message']
   obj=json.loads(next(q for q in msg['tool_calls'] if q['id']==loc['id'])['function']['arguments'])['object_id']
   loc=next(c for c in e['calls'] if c['result'].get('id')==obj)
  r=loc['result']; xy=r['center_xy_m']
  tool=next(t for t in read(p/f"{loc['i']}.response.json")['choices'][0]['message']['tool_calls'] if t['id']==loc['id'])
  a['offline_only']=dict(locate=json.loads(tool['function']['arguments']),center=xy,reset_distance_mm={n:round(math.dist(x,xy)*1000,2) for n,x in zip(fixture['names'],fixture['xy'])})
  a['local_contrast']=len({x['effect']['eligible_lift'] for x in a['branches']})>1
 swap=P("YZ"+k+".audit")
 if swap.exists():
  b=audit(swap);meta=read(R/"YZ18f"/k/"fork.json")
  assert meta["parent"]==p.name and len(b["actions"])==1
  a["posthoc"]=dict(source="cross-prefix",run=b["run"],trace=b["trace_sha"],meta=meta,effect=b["actions"][0])
 print(json.dumps(a,ensure_ascii=False))
