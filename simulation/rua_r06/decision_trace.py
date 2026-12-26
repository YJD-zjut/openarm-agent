"""Post-exit public decisions and commands; no inference from hidden reasoning."""
import json,sys,hashlib
from pathlib import Path
from rua_r06.reconcile import lines,check


def trace(root):
    events=lines(next(root.glob('?'*32+'.jsonl')))
    check(events[-1]['kind']=='end','must be terminal')
    starts={e['turn']:e for e in events if e['kind']=='preflight'}
    out=[]
    for e in events:
        if e['kind']!='charge':continue
        turn=e['turn']
        wire=(root/f'{turn}.wire').read_bytes()
        check(hashlib.sha256(wire).hexdigest()==starts[turn]['wire'],'wire')
        path=root/f'{turn}.response'
        raw=path.read_bytes()
        m=json.loads(raw)['choices'][0]['message']
        text=m.get('content') or ''
        calls=m.get('tool_calls') or []
        relevant=any(s in text.lower() for s in ('negative','positive','signal','red','blue'))
        # Commands are retained regardless of whether a direction was mentioned.
        if not relevant and not calls:continue
        ids={c['id'] for c in calls}
        receipts=[r for r in events if r['kind']=='receipt' and r['call_id'] in ids]
        out.append(dict(turn=turn,wire_sha256=starts[turn]['wire'],response_sha256=hashlib.sha256(raw).hexdigest(),
                        content=text,calls=calls,receipts=receipts))
    return dict(run=root.name,decisions=out,scope='Public message content and selected tools, hashed original inputs and receipts. Lexical retrieval is not semantic annotation, an executable commitment, revision identity or causal evidence. No hidden reasoning read.')


if __name__=='__main__':print(json.dumps(trace(Path(sys.argv[1])),indent=2,allow_nan=False))
