"""Offline branch-verified local supervision. Do not relabel task success."""
from assess18o import *
from study import validate
from verify18m import messages
from collections import defaultdict
out=D/'data';out.mkdir(exist_ok=True)
index=[];groups=defaultdict(list);seen=set()
def accept(group,sample,scope,i):
 raw=json.dumps(sample,ensure_ascii=False)
 assert not any(x in raw for x in ['reasoning_content','body_xpos','trace_sha','evaluation/'])
 sha=hashlib.sha256(raw.encode()).hexdigest()
 if sha in seen:return
 seen.add(sha)
 index.append(dict(file=group,row=len(groups[group]),scope=scope,turn=i,sha256=sha,run=p.name,trace=a['trace_sha'],layout={'1':'1842','2':'1851'}[k[1]]))
 groups[group].append(raw)
rows=list(data(D/'evaluation'))
def first_item(a):
 g=a['actions'][0]
 assert g['tool']=='execute_grasp_attempt' and g['completed']
 n,=held(a,g)
 return n.removesuffix('_1').replace('_',' ')
pairs={a['key']:first_item(a) for a in rows if a['mode']=='OA'}
for a in rows:
 if a['mode']!='OA':continue
 p=R/a['run'];k=a['key'];e=read(p/'events.json')
 def step(i):
  f,=read(p/f'{i}.response.json')['choices'][0]['message']['tool_calls']
  return f
 for op in a['actions']:
  if not (op.get('eligible_lift') or op.get('placed')):continue
  i=op['turn'];f=step(i);assert f['function']['name']==op['tool']
  d=read(p/f'{i}.request.json')
  for m in d['messages']:
   m.pop('reasoning_content',None)
   if m['role']=='assistant':
    assert m.get('tool_calls');m['content']=None
  args=json.loads(f['function']['arguments'])
  validate(args,next(t['function']['parameters'] for t in d['tools'] if t['function']['name']==op['tool']))
  assert all(v in json.dumps(d['messages']) for n,v in args.items() if n.endswith('_id'))
  accept('tool',dict(messages=d['messages']+[dict(role='assistant',content=None,tool_calls=[f])],tools=d['tools']),op['tool'],i)
 # Only a single stable lift establishes a local label. Exclude ambiguous outcomes.
 if not a['actions']:continue
 g=a['actions'][0];i=g['turn'];items=held(a,g)
 if not g.get('completed') or len(items)!=1:continue
 item=items[0];actual=item.removesuffix('_1').replace('_',' ')
 alternate=pairs[('P' if k[0]=='B' else 'B')+k[1]]
 assert actual!=alternate
 for t,label in [(actual,'match'),(alternate,'mismatch')]:
  q=messages(p,t)
  accept('identity',dict(messages=q+[dict(role='assistant',content=label)]),'held_identity',i)
 # Stage the actual action and observation, not semantic certainty about every point in its box.
 preview=json.loads(step(i)['function']['arguments'])['preview_id']
 loc=next((c for c in e['calls'] if c['tool']=='locate_object' and any(u['preview_id']==preview for u in c['result'].get('preview',{}).get('options',[]))),None)
 if loc is None:continue
 b=json.loads(step(loc['i'])['function']['arguments'])
 evidence=read(p/f"{loc['i']}.request.json")['messages']
 imgs=next(m['content'] for m in reversed(evidence) if m['role']=='user' and isinstance(m['content'],list))
 for t,label in [(actual,'match'),(alternate,'mismatch')]:
  prompt=f"Global and wrist views. Would the grasp proposed on {b['camera']} region {b['box']} (xyxy, 0-1000) pick up {t}? Answer match, mismatch or uncertain."
  accept('region_review',dict(messages=[dict(role='user',content=imgs+[dict(type='text',text=prompt)]),dict(role='assistant',content=label)]),'review_only_single_grasp',i)
for group,rows in groups.items():(out/(group+'.jsonl')).write_text('\n'.join(rows)+'\n')
(D/'index.json').write_text(json.dumps(index,indent=1))
print(Counter(x['scope'] for x in index))
