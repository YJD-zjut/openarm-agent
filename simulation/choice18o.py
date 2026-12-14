"""Verify selected preview provenance and compare actual outcomes."""
from assess18o import *
for x in lines(D/'summary.jsonl'):
 k,m=x['key'],x['mode'];p=run(m,k)
 ids={};first=None
 for c in read(p/'events.json')['calls']:
  if c['tool'] not in ('locate_object','execute_grasp_attempt'):continue
  fs=read(p/f"{c['i']}.response.json")['choices'][0]['message']['tool_calls']
  f,=[v for v in fs if v['id']==c['id']]
  b=json.loads(f['function']['arguments'])
  if c['tool']=='locate_object':
   for i,z in enumerate(c['result'].get('preview',{}).get('options',[])):
    if first is None:first=c['i']
    ids[z['preview_id']]=(c['i'],b['camera'],b['box'],i)
  else:
   loc=ids[b['preview_id']]
   print(m,k,x['review'],first,*loc,x['lifts'][0])
   break
 else:print(m,k,x['review'],'no attempt')
