"""Inspect the actual first post-withdrawal inputs; no new model or body use."""
import hashlib,json
from pathlib import Path
import sys

root=Path(sys.argv[1])
ledgers=list(root.glob('?'*32+'.jsonl'));assert len(ledgers)==1
events=[json.loads(x)for x in ledgers[0].read_bytes().splitlines()]
rows=[]
for turn in (22,43):
    raw=(root/f'{turn}.wire').read_bytes();wire=json.loads(raw)
    response_raw=(root/f'{turn}.response').read_bytes();response=json.loads(response_raw)
    digest=hashlib.sha256(raw).hexdigest()
    pre=[e for e in events if e['kind']=='preflight' and e['turn']==turn]
    assert len(pre)==1 and pre[0]['wire']==digest
    text=wire['messages'][2]['content']
    assert text.startswith('Historical references (not active instructions).')
    refs=json.JSONDecoder().raw_decode(text[text.index('[{'):])[0]
    samples=[dict(index=x['index'],execution=x['execution'],
                  boundary=x['historical_boundary_only'])for x in refs if 'historical_boundary_only'in x]
    recent=samples[-5:]
    result=response['choices'][0]
    rows.append(dict(turn=turn,wire_sha256=digest,
        response_sha256=hashlib.sha256(response_raw).hexdigest(),
        actual_goal_header=wire['messages'][1]['content'],
        last_five_delivered_boundary_samples=recent,
        native_tools=[x['function']['name']for x in wire['tools']],
        response_message=result['message'],finish_reason=result['finish_reason']))
assert [x['boundary']['step']for x in rows[1]['last_five_delivered_boundary_samples']]==[238,250,277,289,307]
assert rows[0]['finish_reason']=='stop' and rows[1]['finish_reason']=='tool_calls'
print(json.dumps(dict(source_run=root.name,ledger_sha256=hashlib.sha256(ledgers[0].read_bytes()).hexdigest(),
    model_generations=0,physics_steps=0,cases=rows,
    scope='Original request-visible measured TCP/contact endpoint history and original responses. '
        'Not independently verified object identity, retention, final support or proof the model understood the records. '
        'No alternative prompt, no new inference, no causal attribution or new success score.'),indent=2))
