"""B6 only. No repeated fork duplicates or claims about task recovery."""
from verify18m import *
from glance18n import data
from study import validate
import hashlib,io
from PIL import Image
N=Path('../../v18n')
a,=[x for x in data(N/'evaluation') if x['mode']=='ND']
p=R/a['run'];dest=N/'data';dest.mkdir(exist_ok=True)
assert a['actions'][0]['eligible_lift'] and a['actions'][-1]['placed']
assert all('bbq_sauce_1_main' in x['gripped'] for x in a['track'][a['actions'][0]['steps']-14:a['actions'][0]['steps']-9])
groups={};index=[]
def add(kind,messages,**kwargs):
 out=json.dumps(dict(messages=messages,**kwargs),ensure_ascii=False)
 assert all(x not in out for x in ['reasoning_content','trace_sha','evaluation/','body_xpos'])
 for m in messages:
  if isinstance(m['content'],list):
   for v in m['content']:
    if v['type']=='image_url':Image.open(io.BytesIO(base64.b64decode(v['image_url']['url'].split(',')[1],validate=True))).verify()
 rows=groups.setdefault(kind,[])
 index.append(dict(group='B6',run=p.name,kind=kind,row=len(rows),trace=a['trace_sha'],sha256=hashlib.sha256(out.encode()).hexdigest()))
 rows.append(out)
for t in ['bbq sauce','chocolate pudding']:
 add('identity',messages(p,t)+[dict(role='assistant',content='match' if t=='bbq sauce' else 'mismatch')])
for op in a['actions']:
 i=op['turn'];d=read(p/f'{i}.request.json')
 for m in d['messages']:
  m.pop('reasoning_content',None)
  if m['role']=='assistant':
   assert m['tool_calls'];m['content']=None
 c,=read(p/f'{i}.response.json')['choices'][0]['message']['tool_calls']
 f=c['function'];assert f['name']==op['tool'];args=json.loads(f['arguments'])
 validate(args,next(x['function']['parameters'] for x in d['tools'] if x['function']['name']==f['name']))
 for key,v in args.items():
  if key.endswith('_id'):assert v in json.dumps(d['messages'])
 add('tool',d['messages']+[dict(role='assistant',content=None,tool_calls=[c])],tools=d['tools'])
for name,rows in groups.items():(dest/(name+'.jsonl')).write_text('\n'.join(rows)+'\n')
(N/'index.json').write_text(json.dumps(index,indent=1))
print({g:len(v) for g,v in groups.items()})
