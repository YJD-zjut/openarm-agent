"""Closed first four native exchanges only; ongoing S028 is not rescored."""
import hashlib,json
from pathlib import Path
r=Path('runs/55dcfd803a3c432dbf9a158cd9d343e1')
ledger=next(r.glob('?'*32+'.jsonl'))
pre={e['turn']:e for e in map(json.loads,ledger.read_text().splitlines()) if e['kind']=='preflight'}
rows=[]
for i in range(1,5):
 wraw=(r/f'{i}.wire').read_bytes();oraw=(r/f'{i}.response').read_bytes()
 w=json.loads(wraw);out=json.loads(oraw);p=pre[i];u=out['usage']
 assert u['prompt_tokens']==p['expected']
 assert u['prompt_tokens']+u['completion_tokens']==u['total_tokens']
 assert 0<=u['completion_tokens']<=w['max_tokens']
 assert out['model']=='qwen4'
 assert 'plan_image' in [t['function']['name'] for t in w['tools']]
 rows.append(dict(turn=i,wire_sha256=hashlib.sha256(wraw).hexdigest(),response_sha256=hashlib.sha256(oraw).hexdigest(),
  expected=p['expected'],usage=u,max_tokens=w['max_tokens'],plan_image_offered=True))
print(json.dumps(dict(run=r.name,exchanges=rows,model_generations=0,physical_steps=0,
 scope='Read-only audit of existing first four actual requests/responses; ongoing episode, no final outcome or action-visualization use claim.'),indent=2))
