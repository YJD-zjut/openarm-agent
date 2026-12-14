"""Oracle grading. One letter or one word exact after trim. Other text invalid."""
from pathlib import Path
import json
from collections import Counter
M=Path('../../v18m')
load=lambda f:json.loads(f.read_text())
truth={z['mode']+z['key']:z['lifted'][0].removesuffix('_1') for z in map(json.loads,(M/'summary.jsonl').read_text().splitlines())}
results=[]
for p in sorted((M/'verify').glob('*.request.json')):
 key=p.name.split('.')[0];episode,target=key.split('-',1)
 y='match' if truth[episode]==target else 'mismatch'
 entry=dict(key=key,label=y)
 req=load(p)
 for i in ('word','0','1'):
  q=p if i=='word' else M/'order'/(key+'-'+i+'.request.json')
  assert load(q)['messages'][0]['content'][:-1]==req['messages'][0]['content'][:-1]
  data=load(q.with_name(q.name.replace('request','response')))
  r=data['response'];a=r['choices'][0]['message']['content'].strip()
  choices=['match','mismatch']
  if i=='1':choices.reverse()
  dec=dict(zip(['A','B','C'] if i!='word' else choices+['uncertain'],choices+['uncertain'])).get(a,'invalid')
  entry[i]=dict(decision=dec,correct=y==dec,seconds=data['s'],tokens=r['usage']['total_tokens'])
 results.append(entry)
assert len(results)==12
for i in ('word','0','1'):
 print(i,Counter((z['label'],z[i]['decision']) for z in results),sum(z[i]['correct'] for z in results),sum(z[i]['tokens'] for z in results),round(sum(z[i]['seconds'] for z in results),2))
print('both correct',sum(z['0']['correct'] and z['1']['correct'] for z in results))
(M/'identity_scores.jsonl').write_text(''.join(json.dumps(z)+'\n' for z in results))
