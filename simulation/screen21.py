"""Offline screening only. Never feed this file or its output to the actor."""
from index20a2 import P,R,audit,read,sha
import hashlib,json,sys

def score(k,m):
 a=audit(P(k+m+'.audit'))
 p=R/a['run']
 e=read(p/'events.json');h=read(p/'history.json')[-1]
 req=e['requests']
 a.update(source='autonomous',answer=h.get('content') if h['role']=='assistant' else None,
     termination=e['termination'],requests=len(req),wall_s=e['wall_s'],request_s=sum(q['s'] for q in req),
     tokens=sum(q['usage']['total_tokens'] for q in req) if all(q.get('usage') for q in req) else None)
 def args(c):
  msg=read(p/f"{c['i']}.response.json")['choices'][0]['message']
  return json.loads(next(f['function']['arguments'] for f in msg['tool_calls'] if f['id']==c['id']))
 a['first']=None
 for i,c in enumerate(e['calls']):
  if c['tool']!='execute_grasp_attempt' or 'after' not in c['result']:continue
  pick=args(c)['preview_id']
  for u in reversed(e['calls'][:i]):
   z=u['result'];opts=z.get('preview',z).get('options',[])
   if any(x['preview_id']==pick for x in opts):break
  rank=next(j for j,x in enumerate(opts) if x['preview_id']==pick)
  if u['tool']=='prepare_grasp_preview':
   oid=args(u)['object_id']
   u=next(f for f in e['calls'][:i] if f['result'].get('id')==oid)
  loc=args(u);t=c['i']
  def ref(i):
   f=p/f'{i}.request.json'
   return dict(path=str(f),sha=sha(f),response=sha(p/f'{i}.response.json'))
  a['first']=dict(ground=ref(u['i']),action=ref(t),camera=loc['camera'],box=loc['box'],query=loc['query'],
     mask_sha=sha(p/(u['result']['id']+'.png')),xy=u['result']['center_xy_m'],rank=rank,choice=pick,count=len(opts),effect=a['actions'][0],
     before=c['result']['before']['steps'],prefix_tokens=sum(q['usage']['total_tokens'] for q in req[:t+1]))
  break
 snaps=[c['result']['snapshot_id'] for c in e['calls'] if c['tool']=='get_robot_snapshot' and 'snapshot_id' in c['result']]
 a['views']=[sha(p/(snaps[0]+cam+'.png')) for cam in ('agentview','robot0_eye_in_hand')] if snaps else []
 return a

def delta(x,y):
 if x is None or y is None:return 'unpaired'
 return {(1,0):'harm',(0,1):'gain',(1,1):'both_pass',(0,0):'both_fail'}[x['eligible_lift'],y['eligible_lift']]

def pair(k):
 d=R/'cross14'/('20'+k[1:])
 src=read(d/'source.json'); assert src['valid'] and sha(d/'states.npy')==src['sha']
 a,b=[score(k,m) for m in ['QA','QB']]
 x,y=a['first'],b['first']
 same=bool(a['views'] and a['views']==b['views'])
 forks=[];alt=None
 for f in sorted(P('.').glob('X?'+k+'.audit')):
  z=audit(f);meta=read(R/(z['mode']+'18f')/k/'fork.json')
  assert meta['parent']==a['run'] and meta['original']==x['choice']
  effect=next(iter(z['actions']),None)
  if meta['rank']==x['rank']:
   assert effect==x['effect']
   assert (R/a['run']/'evaluation/trace.jsonl').read_bytes().startswith((R/z['run']/'evaluation/trace.jsonl').read_bytes())
  else:
   assert meta['rank']==(x['rank']+1)%x['count']
   alt=effect
  forks.append(dict(source='fixed',rank=meta['rank'],run=z['run'],trace=z['trace_sha'],effect=effect))
 if x and x['before']==10:assert len(forks)==min(2,x['count']) and len({q['rank'] for q in forks})==len(forks)
 local=delta(x and x['effect'],alt)
 cross=delta(x['effect'],y['effect']) if same and x and y and x['before']==y['before']==10 else 'unpaired'
 upstream=None;detail=None
 if cross!='unpaired' and x['rank']<y['count']:
  if x['rank']==y['rank']:
   upstream=cross;detail=dict(source='QB same rank',effect=y['effect'])
  else:
   z=audit(P('YZ'+k+'.audit'));meta=read(R/'YZ18f'/k/'fork.json')
   assert meta['donor']==b['run'] and meta['rank']==x['rank']
   effect=next(iter(z['actions']),None)
   upstream=delta(x['effect'],effect)
   detail=dict(source='fixed QB prefix QA rank',run=z['run'],trace=z['trace_sha'],effect=effect)
 return dict(key=k,qb_rank_change=delta(y['effect'],detail['effect']) if detail and detail['source'].startswith('fixed') else 'unpaired',upstream=upstream,detail=detail,split='dev',fixture=src,matched_views=same,low=a,none=b,forks=forks,
             local=local,low_to_none=cross,review_local=local in ['gain','harm'],
             review_prefix=cross in ['gain','harm'],preserve=bool(a['strict'] or b['strict']),
             training_allowed=False,reason='dev only, observation sufficiency not certified')
if __name__=='__main__':
 rows=[pair(k) for k in sys.argv[1:]]
 assert len({r['fixture']['sha'] for r in rows})==len(rows)
 for r in rows: print(json.dumps(r,ensure_ascii=False))
