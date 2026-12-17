"""Read-only audit of truncated and completed R03-B episodes."""
from r03_links import join
from r03_cost import summarize
from r02e_audit import verify,rows
from r02_clock_check import check_steps
from r03b_metrics import root
from pathlib import Path
import json,numpy as np,hashlib
base=Path('r03b_data')

def clock(k):
    p=base/k
    ticks=list(rows(p/'clock.jsonl'))
    trace=list(rows(p/'evaluation/trace.jsonl'))
    audits=list(rows(p/'control/audit.jsonl'))
    inputs=check_steps(ticks,trace,audits)
    assert len(trace)==314 and [r['end'] for r in audits[:5]]==[10,21,31,40,50]
    origin=next(r['ns'] for r in ticks if r['step']==50 and r['kind']=='sample')
    end=ticks[-1]['ns']
    cs=[json.loads(f.read_bytes()) for f in sorted(p.glob('candidate-*.json'))]
    events=list(rows(next(p.glob('?'*32+'.jsonl'))))
    for i,c in enumerate(cs,1):
        for suffix,key in [('wire','wire'),('response','response_sha')]:
            assert c[key]==json.loads((p/'files.json').read_bytes())[f'{i}.{suffix}']
    return dict(ms_from_step50=[[(c[key]-origin)/1e6 for key in ('send_ns','ready_ns')] for c in cs],
                after_last_ms=(cs[-1]['ready_ns']-end)/1e6,remaining=370-len(trace),
                late_call=cs[-1]['call'],handoff=[e for e in events if e['kind']=='handoff'],
                lag_ms=max((r['ns']-r['due_ns'])/1e6 for r in inputs),
                late_dispatched=any(e.get('intent',{}).get('call_id')==cs[-1]['call'][0] for e in events))

def audit():
    items=list(summarize(base))
    for x in items:
        p=base/x['trial']
        verify(p)
        if not (p/'control').exists():continue
        x['calls_linked']=join(p)
        e=list(rows(next(p.glob('?'*32+'.jsonl'))))
        assert e[-1]['kind']=='end' and not e[-1]['unknown']
        x['exit']=e[-1]
        x['evidence']=[r for r in e if r['kind'] in ('answer','dependency_check','isolated')]
        if p.name in ('D1','D2'):x['clock']=clock(p.name)
    assert (base/'D1/1.wire.refs').read_bytes()==(base/'D2/1.wire.refs').read_bytes()
    return items
if __name__=='__main__':
    items=audit()
    (base/'summary.json').write_text(json.dumps(items,indent=1))
    for r in items:print(r['trial'],r['steps'],len(r['calls']),r['total'],str(r.get('clock',''))[:185])
    print(sum(i['steps'] for i in items),sum(len(i['calls']) for i in items),sum(i['total'] for i in items))
