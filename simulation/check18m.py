"""Dry run of last-turn supervision with evidence and hashes; no weight updates."""
from pathlib import Path
import json,hashlib,base64,io
from PIL import Image
from collections import Counter
from study import validate
M=Path('../../v18m')
load=lambda f:json.loads(f.read_text())
refs=list(map(json.loads,(M/'provenance.jsonl').read_text().splitlines()))
seen=Counter();balance=Counter()
for r in refs:
 line=(M/'data'/(r['file']+'.jsonl')).read_text().splitlines()[r['row']]
 assert hashlib.sha256(line.encode()).hexdigest()==r['sha256']
 s=json.loads(line);msg=s['messages'][-1];assert msg['role']=='assistant'
 for m in s['messages']:
  for x in m.get('content') or [] if isinstance(m.get('content'),list) else []:
   if x['type']=='image_url':
    im=Image.open(io.BytesIO(base64.b64decode(x['image_url']['url'].split(',')[1],validate=True)));im.verify()
 if r['file']=='identity':
  target=s['messages'][0]['content'][-1]['text'].split('gripper the ')[1].split('?')[0]
  balance[r['layout'],target,msg['content']]+=1
 else:
  f=msg['tool_calls'][0]['function']
  validate(json.loads(f['arguments']),next(t['function']['parameters'] for t in s['tools'] if t['function']['name']==f['name']))
 seen[r['scope']]+=1
assert all(balance['P5',t,l]==1 for t in ['orange juice','chocolate pudding','bbq sauce'] for l in ['match','mismatch'])
print(seen,balance)
def usage(rs):
 return len(rs),sum(x['total_tokens'] for x in rs)
summary=list(map(json.loads,(M/'summary.jsonl').read_text().splitlines()))
for v in summary:print(v['mode'],v['key'],v['tools'],v['requests'],v['tokens'],round(v['wall_s'],2))
for root in ('draws','verify'):
 files=sorted((M/root).glob('*/[12].json' if root=='draws' else '*.response.json'))
 data=[load(p) for p in files]
 print(root,usage([x['response']['usage'] for x in data]),sum(x.get('s',x.get('seconds')) for x in data))
 if root=='verify':
  for p,x in zip(files,data):
   answer=x['response']['choices'][0]['message']['content'].strip()
   print(p.stem,len(answer),answer[-16:].replace('\n',' '))
