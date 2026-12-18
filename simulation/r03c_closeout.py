"""Read-only last-turn replay. No worker, no tools, no dispatch."""
import json,time
from pathlib import Path
from r01_v2_agent import send_http,usage
from r01_v2_count import count
from r02e_audit import verify

def build(root):
    verify(root)
    events=list(map(json.loads,next(root.glob('?'*32+'.jsonl')).read_bytes().splitlines()))
    last=events[-1]
    assert last['kind']=='end' and last['locked'] and not last['unknown']
    r,=[e for e in events if e['kind']=='isolated']
    reply=json.loads((root/'20.response').read_bytes())['choices'][0]['message']
    call,=reply['tool_calls']
    receipt,=[e for e in events if e['kind']=='receipt' and e['call_id']==call['id']]
    ref=json.loads(call['function']['arguments'])['ref']
    plan,=[e['record'] for e in events if e['kind']=='workspace_plan' and e['record']['ref']==ref]
    assert call['function']['name']=='execute_plan'
    assert dict(receipt['result'],original_move=plan['args'],resolved_frame='world point m, orientation xyzw')==r['receipt']
    wire=json.loads((root/'20.wire.refs').read_bytes())
    return dict(model=wire['model'],temperature=wire['temperature'],reasoning_effort=wire['reasoning_effort'],max_tokens=4096,
        messages=[dict(role='system',content='Read-only session closeout. No tools or further execution. Report task status, evidence and uncertainty.'),
                  wire['messages'][1],dict(role='assistant',content='',tool_calls=[call]),
                  dict(role='tool',tool_call_id=call['id'],content=json.dumps({k:r[k] for k in ['receipt','physical_stop']}))])

if __name__=='__main__':
    p=Path('r03c_data')
    w=build(p/'C22')
    assert w['messages'][1]['role']=='user'
    audit={}
    n=count(w,audit,text_diagnostic=True)
    assert 0<n<=32768-4096
    out=Path('r03c_closeout')
    out.mkdir()
    raw=json.dumps(w).encode()
    (out/'input.wire').write_bytes(raw)
    start=time.monotonic()
    status,b=send_http(raw,75)
    (out/'output.response').write_bytes(b)
    v=json.loads(b)
    print(status,usage(n,v),time.monotonic()-start)
    print(v['choices'][0]['message']['content'][:240])
