"""Verify exact pre-action model request, option order and visual previews."""
from pathlib import Path
import hashlib,json
def rows(p):return list(map(json.loads,p.read_text().splitlines()))
for v in rows(Path('../../d43p/release/plans.jsonl')):
 d=Path('runs')/v['run'];events=rows(d/(d.name+'.jsonl'))
 key=next(z for z in events if z['kind']=='commit_check')
 p=next(z for z in events if z['kind']=='proposal' and z['tool']=='execute_grasp_attempt')
 turn=p['turn'];ids=json.loads((d/f'{turn}.refs.json').read_text())
 context=rows(d/'context.jsonl')[turn];wire=(d/(context['wire']+'.wire')).read_bytes()
 assert not context['blocked'] and hashlib.sha256(wire).hexdigest()==context['wire']
 messages=json.loads(wire)['messages']
 opts=[json.loads(m['content'])['preview']['options'] for m in messages if m['role']=='tool' and 'preview' in json.loads(m['content'])][-1]
 assert [{k:x for k,x in o.items() if k!='preview_id'} for o in opts]==v['base']
 aliases=[o['preview_id'] for o in opts]
 assert aliases[0]==ids[key['preview']]
 shown=[ids[z['preview']] for z in events if z['kind']=='presented' and z['turn']<=turn]
 print(json.dumps(dict(run=d.name,mode=v['mode'],key=v['key'],source=p['source'],options=aliases,shown=shown,committed=ids[key['preview']],wire=context['wire'])))
