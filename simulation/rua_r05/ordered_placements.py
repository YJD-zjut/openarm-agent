"""Offline task-bound physical windows. Exact known task files, no ordinal identity."""
import json,sys
from pathlib import Path
from hashlib import sha256
from rua_r05.placement_windows import partition,placement,verify_boxes
from rua_r05.signal_history import one,check

def evaluate(root):
    root=Path(root)
    ledger=one(root.glob('?'*32+'.jsonl'));data=root/'evaluation/a11.jsonl'
    events=list(map(json.loads,ledger.read_bytes().splitlines()))
    check(events[-1]['kind']=='end','unfinished')
    scene=one(e for e in events if e['kind']=='r05_config')['scene']
    check(scene in ('R04F','R05W'),'scene')
    verify_boxes(root/'actual.xml',scene)
    protocol=Path(__file__).parent/'protocol'
    bindings={(protocol/name).read_text().strip():body for name,body in
              [('R05S005.txt',19),('R05S003.txt',21)]}
    tasks=[one(e for e in events if e['kind']=='current_user_task')]+[e for e in events if e['kind']=='research_followup']
    check(1<=len(tasks)<=2 and all(e['task'] in bindings for e in tasks),'unbound task')
    check(len({e['task'] for e in tasks})==len(tasks),'repeated task')
    rows=list(map(json.loads,data.read_bytes().splitlines()))
    if len(tasks)==2:
        k=events.index(tasks[1]);parts=partition(rows,events[:k],events[k:])
    else:
        start=next(i for i,r in enumerate(rows) if r['terminal'])
        parts=[rows[start:]]
    outcomes=[dict(task_id=t['id'],task=t['task'],body=bindings[t['task']],
        physical=placement(p,bindings[t['task']])) for t,p in zip(tasks,parts)]
    return dict(run=root.name,end=events[-1],windows=outcomes,
        task_success=None,learning_eligibility=None,
        hashes={str(p.relative_to(root)):sha256(p.read_bytes()).hexdigest() for p in (ledger,data)},
        scope='Task-bound per-window measurements only; original criteria unchanged.')

if __name__=='__main__':print(json.dumps(evaluate(sys.argv[1]),indent=2,allow_nan=False))
