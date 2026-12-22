"""Offline hash and paired decision check; no tool execution."""
from pathlib import Path
import sys,json
from hashlib import sha256
from rua_r05.signal_history import check,one
from r04a_watch import decode
from r01_a11 import validate_batch

def audit(root):
    cells={}
    frozen=json.loads((Path(__file__).parents[2]/'protocol/R05D066-073.json').read_bytes())
    for spec in frozen:
        tag=spec['tag']
        meta=json.loads((root/f'{tag}.json').read_bytes())
        check(all(meta[k]==v for k,v in spec.items()),'registration')
        request=(root/f'{tag}.wire').read_bytes()
        raw=(root/f'{tag}.response').read_bytes()
        check(sha256(request).hexdigest()==meta['sha'] and sha256(raw).hexdigest()==meta['response_sha'],'hash')
        v=json.loads(raw)
        check(v['usage']['total_tokens']==meta['total'] and v['usage']['prompt_tokens']==spec['prompt'],'usage')
        c=one(v['choices'])
        kind,delta=decode(one(validate_batch(c,{})) if c['message'].get('tool_calls') else None)
        cells[tag]=dict(**spec,kind=kind,argument=delta,
            direction_ok=delta[0]*spec['expected_sign']>0 if kind=='shift' else None,
            x_only_30mm=abs(delta[0])==.03 and delta[1:]==[0,0] if kind=='shift' else None,
            seconds=meta['seconds'],total=meta['total'],reasoning=v['usage']['completion_tokens_details']['reasoning_tokens'],
            response_sha=meta['response_sha'])
    return cells
print(json.dumps(audit(Path(sys.argv[1])),indent=2))
