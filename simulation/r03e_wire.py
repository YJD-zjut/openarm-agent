"""Count only actually received tools and exact repeated requests, never inferred intent."""
import json,sys,hashlib
from pathlib import Path
from r02_pack import restore

def audit(tag):
    src=Path('r03c_data')/tag
    restore(src,None)
    out=[]
    seen=set()
    for f in sorted(src.glob('*.response'),key=lambda p:int(p.stem)):
        w=json.loads((src/(f.stem+'.wire.refs')).read_bytes())
        resp=json.loads(f.read_bytes())
        tools=w.get('tools',[])
        available=[t['function']['name'] for t in tools]
        pending=[]
        for c in resp['choices'][0]['message'].get('tool_calls') or []:
            fn=c['function']
            name=fn['name']
            args=fn['arguments']
            key=(name,json.dumps(json.loads(args),sort_keys=True))
            pending.append(dict(name=name,offered=name in available,repeat=key in seen))
            seen.add(key)
        out.append(dict(turn=int(f.stem),tool_count=len(tools),
            schema=hashlib.sha256(json.dumps(tools,sort_keys=True).encode()).hexdigest(),
            gripper='gripper' in available,workspace='workspace' in available,calls=pending,
            prompt=resp['usage']['prompt_tokens'],cache=resp['timings']['cache_n'],
            tokens=resp['usage']['total_tokens'],infer_ms=sum(resp['timings'][k] for k in ('prompt_ms','predicted_ms'))))
    summary=json.loads(src.with_suffix('.json').read_bytes())
    assert sum(t['tokens'] for t in out)==summary['tokens']
    return dict(steps=summary['steps'],span_s=summary['file_span_s'],turns=out,
        totals={k:sum(t[k] for t in out) for k in ('tokens','cache','prompt','infer_ms')},
        identical_call_count=sum(c['repeat'] for t in out for c in t['calls']))
if __name__=='__main__':print(json.dumps({t:audit(t) for t in sys.argv[1:]},indent=2))
