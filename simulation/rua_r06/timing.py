from pathlib import Path
import json, sys
def measure(t):
    base=Path("rua_r06/results/R06S"+t)
    read=lambda f:json.loads((base/(f+".json")).read_bytes())
    h=read('handoff')
    d=read('draft_trace')
    c=read('session_cost')
    root=Path('runs')/c['run']
    events=[json.loads(x) for x in next(root.glob('?'*32+'.jsonl')).read_text().splitlines()]
    pre={e['turn']:e['wall_ns'] for e in events if e['kind']=='preflight'}
    windows={e['execution']:e for e in events if e['kind']=='latest_window' and e['projected']}
    out=[]
    for r in h['rows']:
        if not r['projected']: continue
        e=windows[r['execution']]
        last=e['stages'][-1]
        at=last['capture_ns']
        ms=lambda x:round((x-at)*1e-6,3) if x else None
        turn=r['first_wire']
        future=next((x for x in d['dispatch'] if x['dispatch_ns']>=pre[turn]),None)
        out.append(dict(execution=e['execution'],step=r['step'],capture_ns=at,
            ready_ms=round(r['capture_to_return_ms']+r['ready_vs_return_ms'],3),
            prepared_before_last_count=r["before_last_input"],latest_ready_before_last=r["ready_vs_last_input_ms"]<0,wire_turn=turn,wire_ms=ms(pre[turn]),
            next_dispatch_ms=ms(future['dispatch_ns']) if future else None,
            next_ctrl_ms=ms(future['first_input_ns']) if future else None,
            next_execution=future['id'] if future else None))
    return out


if __name__ == '__main__':
    print(json.dumps(measure(sys.argv[1]), indent=2))
