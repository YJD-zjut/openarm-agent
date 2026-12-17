"""Post-run timing ledger. No runtime imports."""
import json,sys,hashlib,math
from pathlib import Path

def summary(run):
    def read(p):
        return list(map(json.loads,p.read_bytes().splitlines()))
    log,=run.glob('?'*32+'.jsonl')
    rows=read(log)
    ticks=read(run/'clock.jsonl')
    mode=json.loads((run/'config.json').read_text())['r02_clock']
    c,=[r for r in rows if r['kind']=='candidate_control']
    first=c['boundary_ns']
    actions={r['step']:r for r in ticks if r['kind']=='input'}
    states={r['step']:r for r in ticks if r['kind']=='sample'}
    effects=[r['result'] for r in rows if r['kind']=='effect']
    assert all(r['status']=='motion_completed' for r in effects)
    start=effects[0]['steps']
    end=start+12*c['idle_segments']
    assert len(actions)==len(states)==effects[-1]['steps']-10
    dist=lambda i: math.dist(states[i]['eef'],[.076,-.09,.2])*1000
    return dict(run=run.name,mode=mode,steps=effects[-1]['steps'],
        first_steps=start,initial_error_mm=dist(start),handoff_error_mm=dist(end),
        last_50ms_mm_s=math.dist(states[start]['eef'],states[start-1]['eef'])*20000,
        idle_steps=end-start,ready_ms=(c['ready']-first)/1e6,
        receive_ms=(c['received']-first)/1e6,
        actual_input_ms=(actions[end+1]['ns']-first)/1e6 if end+1 in actions else None,
        max_abs_schedule_ms=max(abs(r['ns']-r['due_ns']) for r in actions.values())/1e6 if mode!='D0' else None,
        final_eef=states[max(states)]['eef'],
        hashes={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in (log,run/'clock.jsonl',run/'tap.npz',run/'evaluation/trace.jsonl',run/'control/audit.jsonl')})

if __name__=='__main__':
    print(json.dumps([summary(Path(p)) for p in sys.argv[1:]],indent=2))
