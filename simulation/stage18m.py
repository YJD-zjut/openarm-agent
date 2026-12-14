"""Write only supervised input/output to datasets, join by row number in private sidecar."""
from verify18m import *
import hashlib
from collections import Counter
D=M/'data';D.mkdir(exist_ok=True)
def hashfile(p):return hashlib.sha256(p.read_bytes()).hexdigest()
rows=[json.loads(s[5:]) for s in (M/'finaleval').read_text().splitlines() if s.startswith('MROW')]
assert len(rows)==5
groups={};refs=[];summary=[];seen=set()
def admit(kind,data,reason,source):
 raw=json.dumps(data,ensure_ascii=False)
 assert not any(token in raw for token in ['reasoning_content','trace_sha','/runs/','official','evaluation/','body_xpos'])
 digest=hashlib.sha256(raw.encode()).hexdigest()
 assert digest not in seen
 seen.add(digest)
 buf=groups.setdefault(kind,[])
 refs.append(dict(file=kind,row=len(buf),layout=a['key'],run=a['run'],trace=a['trace_sha'],scope=reason,sha256=digest,source=source))
 buf.append(raw)
for a in rows:
 p=R/a['run'];ev=read(p/'events.json');h=read(p/'history.json');tr=a['track'];k=a['key'];mode=a['mode']
 assert hashfile(p/'evaluation/trace.jsonl')==a['trace_sha']
 counts=[v['usage'] for v in ev['requests'] if v['usage']]
 stats=dict(key=k,mode=mode,run=p.name,official=a['official'],steps=a['steps'],wall_s=ev['wall_s'],requests=len(counts),tokens=sum(r['total_tokens'] for r in counts),termination=ev['termination'],final_role=h[-1]['role'],final=str(h[-1]['content'])[:150],tools=len(ev['calls']),actions=a['actions'])
 summary.append(stats)
 for action in a['actions']:
  last=tr[action['steps']-14:action['steps']-9];assert last[-1]['step']==action['steps']
  if action['tool']=='execute_grasp_attempt':
   ids=[n for n,r in last[-1]['rise'].items() if r>50 and all(n+'_main' in z['gripped'] and z['rise'][n]>50 for z in last)]
   stats['lifted']=ids
   if (mode,k) in [('MA','J6'),('MA','P5'),('MB','P5'),('MC','P5')]:
    assert action['completed'] and len(ids)==1
    # Post-hoc balanced cycle within P5. One positive and negative per actual item.
    item=ids[0].removesuffix('_1').replace('_',' ')
    assert item in ['orange juice','bbq sauce','chocolate pudding']
    neg={'orange juice':'bbq sauce','bbq sauce':'chocolate pudding','chocolate pudding':'orange juice'}[item] if k=='P5' else 'chocolate pudding'
    for target in [item,neg]:
     f=M/'verify'/(mode+k+'-'+target.replace(' ','_')+'.request.json')
     msgs=messages(p,target);assert read(f)['messages']==msgs
     label='match' if target==item else 'mismatch'
     admit('identity',dict(messages=msgs+[dict(role='assistant',content=label)]),'identity_only',hashfile(f))
  if action.get('placed') or action.get('eligible_lift'):
   if mode=='MB':continue # avoid within-layout repeated positive
   i=action['turn'];req=read(p/f'{i}.request.json')
   msg=read(p/f'{i}.response.json')['choices'][0]['message']
   call,=msg['tool_calls'];assert call['function']['name']==action['tool']
   for m in req['messages']:
    m.pop('reasoning_content',None)
    if m['role']=='assistant':
     assert m.get('tool_calls');m['content']=None
   # Only supervise the last action, never prior dialogue or a free-text claim.
   context=json.dumps(req['messages'])
   args=json.loads(call['function']['arguments'])
   for name,value in args.items():
    if name.endswith('_id'):assert value in context
   admit('tool',dict(tools=req['tools'],messages=req['messages']+[dict(role='assistant',content=None,tool_calls=[call])]),action['tool'],hashfile(p/f'{i}.response.json'))
 stats['basket_last5']=sorted(set.intersection(*(set(z['basket_contacts']) for z in tr[-5:])))
for name,data in groups.items():(D/(name+'.jsonl')).write_text('\n'.join(data)+'\n')
for name,data in [('provenance',refs),('summary',summary)]:
 (M/(name+'.jsonl')).write_text(''.join(json.dumps(z,ensure_ascii=False)+'\n' for z in data))
print({k:len(v) for k,v in groups.items()})
for s in summary:print(*(s[x] for x in ('mode','key','requests','tokens','steps','official','lifted','basket_last5','termination')))
