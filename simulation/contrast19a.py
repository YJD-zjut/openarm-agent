"""Paired questions about what was lifted, no inferred task or recovery supervision."""
from assess18o import run,read,held,data,Path,json
from verify18m import messages
D=Path('../../v19a')
index=[]
with (D/'contrast.jsonl').open('w') as f:
 for a in data(D/'evaluation'):
  if a['key'] not in ('P7','P8'):continue
  g=a['actions'][0]
  assert g['completed'] and g['tool']=='execute_grasp_attempt'
  obj,=held(a,g)
  assert obj in ('chocolate_pudding_1','basket_1')
  for name in ('chocolate pudding','basket'):
   y='match' if obj==name.replace(' ','_')+'_1' else 'mismatch'
   msg=messages(run('QA',a['key']),name)
   print(json.dumps(dict(messages=msg+[dict(role='assistant',content=y)])),file=f)
   index.append(dict(key=a['key'],trace=a['trace_sha'],steps=g['steps'],target=name,label=y))
assert len(index)==4
(D/'contrast_index.json').write_text(json.dumps(index,indent=1))
