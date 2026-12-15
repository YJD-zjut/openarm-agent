"""Use oracle only to filter the actor's own calls. No hindsight in their input."""
from assess18o import read,R,run,held,data,cost,hashlib,json
from pathlib import Path
from study import validate
D=Path('../../v19a')
seen=set()
def digest(arr):return hashlib.sha256(json.dumps(arr).encode()).hexdigest()
for d in (R/'cross14').glob('*/source.json'):
 if not d.parent.name.isdigit() or int(d.parent.name)>=1901:continue
 s=read(d)
 if s.get('task'):seen.add((s['task'],s.get('index')))
rows=data(D/'evaluation')
assert sorted(a['key'] for a in rows)==['J7','J8','P7','P8']
samples=[];meta=[];summary=[]
for a in rows:
 k=a['key'];p=run('QA',k)
 src=read(R/'cross14'/str(read(p/'config.json')['fixture14'])/'source.json')
 assert (src['task'],src['index']) not in seen
 assert src['index'] not in (11,22,36,48)
 e=read(p/'events.json')
 history=read(p/'history.json')
 target={'P':'chocolate_pudding_1','J':'orange_juice_1'}[k[0]]
 lifts=[held(a,c) for c in a['actions'] if c['tool']=='execute_grasp_attempt' and c['steps']>=14]
 wrong=any(o!=target for group in lifts for o in group)
 strict=bool(a['actions'] and a['actions'][-1].get('placed') and not wrong)
 summary.append(dict(key=k,trajectory=p.name,terminal=a['official'],strict=strict,lifts=lifts,steps=a['steps'],cost=cost(e['requests']),termination=e['termination'],wall=e['wall_s'],final=history[-1]['content'] if history[-1]['role']=='assistant' else None))
 for c in a['actions']:
  if not (c.get('eligible_lift') or (c.get('placed') and not wrong)):continue
  i=c['turn'];q=read(p/f'{i}.request.json');ans=read(p/f'{i}.response.json')['choices'][0]['message']
  if len(ans['tool_calls'])!=1:continue
  f=ans['tool_calls'][0];assert c['tool']==f['function']['name']
  args=json.loads(f['function']['arguments'])
  validate(args,next(t['function']['parameters'] for t in q['tools'] if t['function']['name']==c['tool']))
  for m in q['messages']:
   m.pop('reasoning_content',None)
   if m['role']=='assistant':
    assert m['tool_calls'];m['content']=None
  assert all(v in json.dumps(q['messages']) for n,v in args.items() if n.endswith('_id'))
  x=dict(messages=q['messages']+[dict(role='assistant',content=None,tool_calls=[f])],tools=q['tools'])
  assert not any(z in json.dumps(x) for z in ('reasoning_content','body_xpos','trace_sha','evaluation/'))
  meta.append(dict(key=k,trace=a['trace_sha'],turn=i,scope=c['tool'],sha=digest(x)))
  samples.append(x)
for name,items in [('candidate',samples),('index',meta),('summary',summary)]:
 (D/(name+'.jsonl')).write_text(''.join(json.dumps(v,ensure_ascii=False)+'\n' for v in items))
