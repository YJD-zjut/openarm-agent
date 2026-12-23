"""Offline only: audit logged joints against the frozen scene at each proposal."""
import json,sys
from pathlib import Path
import numpy as np
from r01_shadow import Static
from rua_r05.signal_history import check,one


def audit(root):
    sim=Static(root/'actual.xml')
    ledger=one(root.glob('?'*32+'.jsonl'))
    trace={r['step']:r['state'] for r in map(json.loads,(root/'evaluation/trace.jsonl').read_bytes().splitlines())}
    captures={}
    rows=[]
    for e in map(json.loads,ledger.read_bytes().splitlines()):
        if e['kind']=='sample':
            captures[e['snapshot_id']]=e['state']
        if e['kind']!='workspace_plan':
            continue
        rec=e['record']
        state=captures[rec['snapshot']]
        check(state['id']==rec['state'],'state')
        physical=trace[state['steps']]
        q=np.array(physical[1:1+sim.m.nq])
        path=e['joints']
        np.testing.assert_allclose(q[:7],path[0],atol=1e-9,rtol=0)
        sim.reset(q)
        hits=[(i,h) for i,j in enumerate(path) if (h:=sim.hits(np.array(j)))]
        pred=rec['prediction']
        check(len(path)==pred['samples'],'sample count')
        rows.append(dict(ref=rec['ref'],step=state['steps'],completed=pred['end'] is not None,
                         peak=pred['peak'],args=rec['args'],samples=len(path),hits=hits))
    return rows


if __name__=='__main__':
    print(json.dumps(audit(Path(sys.argv[1])),indent=2))
