"""Offline join only. Never used to issue actions."""
from h2audit import *
import sys
def digest(z):
 return hashlib.sha256(json.dumps(z,sort_keys=True,allow_nan=False).encode()).hexdigest()
def require(cond,why):
 if not cond:raise ValueError(why)
def link(p,events,ledger,scores,bindings):
 index={x['id']:x for x in ledger}
 require(len(index)==len(ledger) and all(k.startswith(p.name+'/') for k in index),'foreign or duplicate event')
 seen=set()
 for exp in ledger:
  if exp['kind']!='experience':continue
  x=index[exp['execution']];d=index[x['decision']];o=index[d['observation']]
  require(x['id'] not in seen and x['decision']==exp['decision'] and o['id']==x['observation']==exp['observation'],'bad chain')
  seen.add(x['id'])
  i=d['intent']['turn']
  c,=[c for c in events if c['i']==i and 'after' in c['result']]
  a=c['args'];z=c['result']
  require(a==d['intent']['args'] and c['tool']==d['intent']['tool'] and digest(z)==exp['receipt_hash'],'receipt mismatch')
  require(o['operation']==x['expected_op']==a['after_operation']==z['operation_number']-1,'operation')
  require(o['steps']==z['before']['steps'],'step')
  origin,=[r for r in bindings if r['turn']==i and r['request']==d['intent']['request_sha']]
  source=origin['source']
  loc,=[v for v in events if v['i']==source['turn'] and v['tool']=='locate_object']
  obj=loc['result'];oid=obj['id']
  require(loc['args']['snapshot_id']==o['snapshot'] and loc['i']<i,'stale source')
  require(all(sha(p/(o['snapshot']+cam+'.png'))==h for cam,h in o['cameras'].items()),'camera mismatch')
  require(sha(p/(oid+'.png'))==source['mask'] and source['rgb']==o['cameras'][loc['args']['camera']],'mask or image mismatch')
  if 'target_id' in a:require(a['target_id']==oid and a['snapshot_id']==o['snapshot'],'target')
  else:require(a['preview_id'] in [v['preview_id'] for v in obj['preview']['options']],'preview')
  score,=[r for r in scores['actions'] if r['turn']==i and r['steps']==z['after']['steps'] and r['tool']==c['tool']]
  yield dict(run=p.name,case=scores['key'],mode=scores['mode'],experience=exp['id'],origin=origin,local_object=oid,operation=exp['operation'],score=score)
 require(len(seen)==2,'missing receipt')
def main():
 data=[json.loads(l[5:]) for l in open('../../eval.log') if l.startswith('MROW ')]
 assert len(data)==14
 for v in data:
  m,k=v['mode'],v['key'];p=R/v['run']
  assert sha(p/'evaluation/trace.jsonl')==v['trace_sha']
  if m=='TC':continue
  ev=read(p/'events.json')['calls']
  ledger=list(map(json.loads,(p/(p.name+'.jsonl')).read_text().splitlines()))
  for r in link(p,ev,ledger,v,list(audit(k))):
   if r['operation']==2:
    r['actual_plan']=read(p/'route.jsonl')
    r['intervention']=read(p/'estimate.json') if (p/'estimate.json').exists() else None
   print(json.dumps(r))
if __name__=='__main__':main()
