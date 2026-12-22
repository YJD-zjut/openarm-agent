"""Offline hash and paired decision check; no tool execution."""
from pathlib import Path
import sys,json
from hashlib import sha256
from rua_r05.signal_history import check,one

def audit(root):
    cells={}
    frozen=json.loads((Path(__file__).parents[2]/'protocol/R05D080-085.json').read_bytes())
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
        message=c['message']
        check(message.get('tool_calls')==meta['calls'] and message.get('content')==meta['text'],'output')
        check(c['finish_reason']==meta['finish'] and v['model']=='qwen4','model')
        w=json.loads(request)
        cid=one(t for m in w['messages'] for t in m.get('tool_calls',[]) if t['function']['name']=='closure_history')['id']
        receipt=one(m for m in w['messages'] if m.get('tool_call_id')==cid)
        data=json.loads(receipt['content'])
        check(data['historical'] and data['status']=='read' and len(data['records'])==(0 if spec['mode']=='e' else 2)
            and ('scope' in data)==(spec['mode']=='c'),'receipt')
        receipt['content']=''
        del w['max_tokens']
        cells[tag]=dict(**meta,other_fields_sha=sha256(json.dumps(w,sort_keys=True).encode()).hexdigest(),
                        output=v['usage']['completion_tokens'])
    for turn in (23,67):
        check(len({v['other_fields_sha'] for v in cells.values() if v['turn']==turn})==1,'paired')
    return cells

print(json.dumps(audit(Path(sys.argv[1])),indent=2,ensure_ascii=False))
