"""Collect compact trace for one-turn H1 diagnostics."""
import json,sys,hashlib
from pathlib import Path

def gather(folder):
    run=Path(folder)
    log,=run.glob('?'*32+'.jsonl')
    def rows(p):
        return list(map(json.loads,p.read_bytes().splitlines()))
    events=rows(log)
    ticks=rows(run/'clock.jsonl')
    candidate,=[r for r in events if r['kind']=='inflight_candidate']
    outcome,=[r for r in events if r['kind']=='handoff_result']
    ref=candidate['prefix_end_ns']
    files=[log,run/'clock.jsonl',run/'tap.npz',run/'1.wire',run/'1.response',run/'evaluation/trace.jsonl',run/'control/audit.jsonl']
    hashes={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in files}
    assert hashes['1.wire']==candidate['wire'] and hashes['1.response']==candidate['response_sha']
    return dict(run=run.name,mode=json.loads((run/'config.json').read_text())['r02_clock'],
                hashes=hashes,model=json.loads((run/'1.response').read_bytes())['usage'],
                candidate=candidate,outcome=outcome,
                action_events=[r for r in events if r['kind'] in ('decision','read','decision_time','receipt') and
                               r.get('wall_ns',0)>candidate['wall_ns']],
                ms_from_ack={k:(candidate[k]-ref)/1e6 for k in ('captured','received','send_ns','response_ns','ready_ns')},
                prefix_last_sample_ms=(next(t['ns'] for t in ticks if t['kind']=='sample' and t['step']==47)-ref)/1e6)

if __name__=='__main__':
    print(json.dumps([gather(p) for p in sys.argv[1:]],indent=2))
