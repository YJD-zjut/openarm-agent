"""Closed S029 native accounting and bound preview-image delivery, not cognition."""
import base64,hashlib,json
from pathlib import Path
root=Path('runs/82a0586f941b40f5b920596fb03d7b9a')
events=list(map(json.loads,next(root.glob('?'*32+'.jsonl')).read_bytes().splitlines()));assert events[-1]['kind']=='end'
pre={e['turn']:e for e in events if e['kind']=='preflight'}
cost=[]
for i in range(1,78):
 wraw=(root/f'{i}.wire').read_bytes();raw=(root/f'{i}.response').read_bytes();w=json.loads(wraw);o=json.loads(raw);u=o['usage']
 assert o['model']=='qwen4' and u['prompt_tokens']==pre[i]['expected']
 assert u['prompt_tokens']+u['completion_tokens']==u['total_tokens'] and 0<=u['completion_tokens']<=w['max_tokens']
 cost.append(dict(turn=i,prompt=u['prompt_tokens'],completion=u['completion_tokens'],wire_sha256=hashlib.sha256(wraw).hexdigest(),response_sha256=hashlib.sha256(raw).hexdigest()))
req=next(e for e in events if e['kind']=='plan_image_request');result=next(e['result']for e in events if e['kind']=='plan_image_result'and e['call_id']==req['call_id']);assert result['status']=='read'
assert not result['new_capture']and not result['executed']and result['execution_authorization']is None
img=(root/result['image_path']).read_bytes();assert hashlib.sha256(img).hexdigest()==result['image_sha256']
w=json.loads((root/'47.wire').read_bytes());receipt=json.loads(next(m['content']for m in w['messages']if m.get('tool_call_id')==req['call_id']));assert receipt['image_sha256']==result['image_sha256']
pics=[c for m in w['messages']if isinstance(m.get('content'),list)for c in m['content']if c['type']=='image_url']
assert any(base64.b64decode(p['image_url']['url'].split(',')[1])==img for p in pics)
choice=json.loads((root/'47.response').read_bytes())['choices'][0]
assert [(c['function']['name'],json.loads(c['function']['arguments']))for c in choice['message']['tool_calls']]==[('execute_plan',{'ref':'p9'})]
source=next(e['record']for e in events if e['kind']=='workspace_plan'and e['record']['ref']=='p9')
assert (source['state'],source['snapshot'])==(result['source_state_id'],result['source_snapshot_id'])
print(json.dumps(dict(run=root.name,all_77_usage_exact=True,requests=cost,
 action_image=dict(request=req,result=result,next_tool_call='execute_plan p9',delivered_png_sha256=hashlib.sha256(img).hexdigest()),
 model_generations=0,physical_steps=0,scope='Actual request/receipt/image/candidate identity and later selection only; not understanding, unique causal effect, physical clearance or success.'),indent=2))
