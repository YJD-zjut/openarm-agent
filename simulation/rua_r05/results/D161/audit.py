"""Summarize public answer, decision, usage and preservation without dispatch."""
import json
from hashlib import sha256
from pathlib import Path
import sys

root=Path(sys.argv[1])
protocol=Path(__file__).resolve().parents[2]/'protocol'
frozen=json.loads((protocol/'D161.json').read_bytes())
rows=[]
for case in frozen:
    tag=case['tag']
    raw=(root/f'{tag}.wire').read_bytes()
    assert sha256(raw).hexdigest()==case['sha']
    meta=json.loads((root/f'{tag}.json').read_bytes())
    assert all(meta[k]==v for k,v in case.items())
    data=(root/f'{tag}.response').read_bytes()
    assert sha256(data).hexdigest()==meta['response_sha']
    packet=json.loads(data)
    assert packet['model']=='qwen4'
    u=packet['usage']
    assert u['total_tokens']==meta['total']==case['prompt']+u['completion_tokens']
    assert u['prompt_tokens']==case['prompt'] and u['completion_tokens']<=case['limit']
    m=packet['choices'][0]['message']
    rows.append(dict(tag=tag,actions=[c['function']['name'] for c in m.get('tool_calls') or []],
        text=m.get('content'),finish=meta['finish'],prompt=case['prompt'],generated=u['completion_tokens'],
        seconds=round(meta['seconds'],3),response_sha=meta['response_sha']))
print(json.dumps(dict(cases=rows,generated=sum(r['generated'] for r in rows),
    tokens=sum(r['generated']+r['prompt'] for r in rows),
    request_seconds=round(sum(r['seconds'] for r in rows),3),dispatch=0,physics=0),indent=2))
