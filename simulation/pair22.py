"""Offline-only paired assessment, never imported by the policy."""
from screen21 import *
import math
def fixtures():
 for i in range(16):
  pair=[read(R/'cross14'/str(2040+i*2+j)/'source.json') for j in [i%2,1-i%2]]
  assert pair[0]['sha']==pair[1]['sha'] and {x['case'][0] for x in pair}=={'P','J'}
  if all(a['valid'] for a in pair):yield [a['case'] for a in pair]
def ranks(k):
 p=R/read(R/'QA18f'/k/'run.json')['run']
 c=read(p/'events.json')['calls']
 for i,t in enumerate(c):
  if t['tool']!='execute_grasp_attempt' or 'after' not in t['result']:continue
  if t['result']['before']['steps']!=10:return
  def args(t):
   m=read(p/f"{t['i']}.response.json")['choices'][0]['message']
   return json.loads(next(q for q in m['tool_calls'] if q['id']==t['id'])['function']['arguments'])
  pick=args(t)['preview_id']
  for u in reversed(c[:i]):
   r=u['result'];opts=r.get('preview',r).get('options',[])
   if any(q['preview_id']==pick for q in opts):break
  j=next(j for j,q in enumerate(opts) if q['preview_id']==pick)
  if len(opts)<2:return
  if u['tool']=='prepare_grasp_preview':
   oid=args(u)['object_id']
   r=next(x['result'] for x in c[:i] if x['result'].get('id')==oid)
  dist=[math.dist(q['contact_m'][:2],r['center_xy_m']) for q in opts]
  near=min(range(len(opts)),key=dist.__getitem__)
  other=near if near!=j else max((n for n in range(len(opts)) if n!=j),key=dist.__getitem__)
  return dict(original=j,alternate=other,nearest=near,offset=dist,options=opts)
def report(keys):
 a,b=[score(k,'QA') for k in keys]
 def prefix(r):return (R/r['run']/'evaluation/trace.jsonl').read_bytes().splitlines()[:10]
 same=bool(a['views'] and a['views']==b['views'] and prefix(a)==prefix(b))
 def lift(r):return bool(r['first'] and r['first']['effect']['eligible_lift'])
 out=dict(keys=keys,source='external/Qwen4-none',training_allowed=False,split='development',matched=same,
  both_lift=lift(a) and lift(b),both_strict=a['strict'] and b['strict'],episodes=[a,b],contrast=None)
 k=keys[0];sel=ranks(k)
 if sel:
  rows=[]
  for j in (sel['original'],sel['alternate']):
   mode='X'+chr(65+j)
   z=audit(P(mode+k+'.audit'));meta=read(R/(mode+'18f')/k/'fork.json')
   assert meta['parent']==a['run'] and meta['choice']==sel['options'][j]['preview_id']
   assert len(z['actions'])==1
   if j==sel['original']:
    assert z['actions'][0]==a['first']['effect']
    assert (R/a['run']/'evaluation/trace.jsonl').read_bytes().startswith((R/z['run']/'evaluation/trace.jsonl').read_bytes())
   rows.append(dict(run=z['run'],trace=z['trace_sha'],effect=z['actions'][0]))
  out['contrast']=dict(**sel,branches=rows,change=delta(*(v['effect'] for v in rows)))
 return out
if __name__=='__main__':
 if sys.argv[1:]==['list']:
  for ks in fixtures():print(*ks)
 elif sys.argv[1:]:
  r=ranks(sys.argv[1])
  if r:print(r['original'],r['alternate'])
 else:
  for ks in fixtures():print(json.dumps(report(ks),ensure_ascii=False))
