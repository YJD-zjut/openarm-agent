"""Portable accounting and real historical read regression, no worker."""
from pathlib import Path
import json,hashlib
from r02e_audit import verify,rows
from r02_clock_check import check_steps
base=Path('r03c_data')
def inspect(p):
    verify(p)
    log=list(rows(next(p.glob('?'*32+'.jsonl'))))
    receipts={x['call_id']:x['result'] for x in log if x['kind']=='receipt'}
    costs=[]
    for f in sorted(p.glob('*.wire.refs'),key=lambda f:int(f.name.split('.')[0])):
        n=int(f.name.split('.')[0])
        resp=p/f'{n}.response'
        w=json.loads(f.read_bytes())
        out=json.loads(resp.read_bytes()) if resp.exists() else {}
        m=out.get('choices',[{}])[0].get('message',{})
        c=m.get('tool_calls',[])
        t=out.get('timings',{})
        costs.append(dict(turn=n,usage=out.get('usage'),error=out.get('error'),response=resp.exists(),
            cache=t.get('cache_n'),service_ms=sum(t[k] for k in ['prompt_ms','predicted_ms']) if t else None,
            calls=[dict(tool=a['function']['name'],cid=a['id'],receipt=receipts.get(a['id'],{}).get('status')) for a in c],
            historical_tiles=[z['text'] for msg in w['messages'] if isinstance(msg.get('content'),list)
                for z in msg['content'] if z.get('text','').startswith('Historical tile')],
            delivered=[msg['tool_call_id'] for msg in w['messages'] if msg['role']=='tool']))
    trace=list(rows(p/'evaluation/trace.jsonl'))
    result=dict(steps=len(trace),exit=log[-1],turns=costs,dispatch=[e['execution'] for e in log if e['kind']=='dispatch'],
                known_tokens=sum((r['usage'] or {}).get('total_tokens',0) for r in costs))
    if (p/'clock.jsonl').exists():
        ticks=list(rows(p/'clock.jsonl'))
        a=list(rows(p/'control/audit.jsonl'))
        if all(c['receipt']['status']=='segment_finished' for c in a):check_steps(ticks,trace,a)
        origin=next(e['ns'] for e in ticks if e['kind']=='sample' and e['step']==50)
        result['candidates']=[dict(ms_from_50=[(v[k]-origin)/1e6 for k in ['send_ns','ready_ns']],call=v['call'])
            for f in sorted(p.glob('candidate-*.json')) for v in [json.loads(f.read_bytes())]]
        result['handoff']=[x for x in log if x['kind']=='handoff']
    return result
if __name__=='__main__':
    result={p.name:inspect(p) for p in sorted(base.iterdir()) if p.is_dir()}
    (base/'summary.json').write_text(json.dumps(result,indent=1))
    for k,d in result.items():
        print(k,d['steps'],len(d['turns']),d['known_tokens'],d['exit']['kind'],len(d['dispatch']))
