"""Independent complete actual-service token-contract accounting, no inference."""
import hashlib,json,os
from pathlib import Path

def main(root):
 p=Path(root)/'raw/55dcfd803a3c432dbf9a158cd9d343e1';events=[json.loads(s) for s in next(p.glob('?'*32+'.jsonl')).read_text().splitlines()];pre={e['turn']:e for e in events if e['kind']=='preflight'};rows=[]
 for turn in range(1,71):
  raw=(p/f'{turn}.wire').read_bytes();w=json.loads(raw);rr=(p/f'{turn}.response').read_bytes();r=json.loads(rr);u=r['usage'];expected=pre[turn]['expected']
  assert hashlib.sha256(raw).hexdigest()==pre[turn]['wire'] and u['prompt_tokens']==expected
  assert u['total_tokens']==u['prompt_tokens']+u['completion_tokens']
  assert 0<=u['completion_tokens']<=w['max_tokens'] and r['model']=='qwen4'
  rows.append(dict(turn=turn,wire_sha256=hashlib.sha256(raw).hexdigest(),response_sha256=hashlib.sha256(rr).hexdigest(),expected=expected,usage=u,output_cap=w['max_tokens'],finish=r['choices'][0]['finish_reason'],plan_image_offered='plan_image' in {x['function']['name'] for x in w['tools']}))
 assert sum(r['usage']['total_tokens'] for r in rows)==1194663
 result=dict(contributor='Monitor',peer_fixed='a844e145',actual_exchanges=rows,all70_expected_equals_service_prompt=True,total_tokens=1194663,completion_tokens=sum(r['usage']['completion_tokens'] for r in rows),first4_completion_tokens=sum(r['usage']['completion_tokens'] for r in rows[:4]),model_calls=0,physical_integrations=0,scope='All actual recorded preflight counts matched service usage and existing generation caps. Stronger actual accounting coverage than first-four summary; no service re-render/tokenization/deployment reproduction, universal stability or future arbitrary tool permutation guarantee. Successful accounting does not mean tool selection was executed or physical task succeeded. Original budgets untouched; no new cognition limit.')
 Path(os.environ['R04_OUTPUT'],'audit.json').write_text(json.dumps(result,indent=2));print('all70 actual service prompt counts match original preflight; usage/caps preserved, no new calls')
if __name__=='__main__':
 import sys
 main(sys.argv[1])
