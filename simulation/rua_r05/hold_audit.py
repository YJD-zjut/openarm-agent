"""Offline R04G single-task retention audit, no simulator advance."""
import json
from hashlib import sha256
from pathlib import Path
from rua_r05.completed_run import collect
from rua_r05.placement_windows import verify_boxes, retention
from rua_r05.signal_history import one, check


def audit(root):
    root = Path(root)
    out = collect(root)
    events = list(map(json.loads, one(root.glob('?'*32+'.jsonl')).read_bytes().splitlines()))
    cfg = one(e for e in events if e['kind']=='r05_config')
    task = one(e for e in events if e['kind']=='current_user_task')
    check(cfg['scene']=='R04G' and task['task'].strip()==
          (Path(__file__).parent/'protocol/R05S016.txt').read_text().strip(), 'binding')
    check(not any(e['kind']=='research_followup' for e in events), 'single task')
    verify_boxes(root/'actual.xml','R04G')
    data = root/'evaluation/a11.jsonl'
    rows = list(map(json.loads,data.read_bytes().splitlines()))
    start = next(i for i,r in enumerate(rows) if r['terminal'])
    rows = rows[start:]
    check(rows[-1]['terminal'], 'terminal sample')
    z = [r['objects']['21']['xyz'][2] for r in rows]
    contact = [r for r in rows if any(b==21 for g,b,ok in r['fingers'])]
    diagnostics = [e for e in events if e['kind'].startswith('rejected_geometry')]
    delivered = []
    for n in range(1,out['root_requests']+1):
        wire = json.loads((root/f'{n}.wire').read_bytes())
        for m in wire['messages']:
            if m['role']=='tool' and 'static estimate for prior requested point' in m['content']:
                delivered.append([n,m['tool_call_id']])
    out.update(target_body=21,measurements=retention(rows,21,z[0]),
               peak_rise_m=max(z)-z[0],finger_samples=len(contact),
               final_links=rows[-1]['objects']['21']['links'],
               diagnostics=diagnostics,delivered=delivered,
               samples=len(rows),physical_sha256=sha256(data.read_bytes()).hexdigest())
    return out


if __name__=='__main__':
    import sys
    print(json.dumps(audit(sys.argv[1]),allow_nan=False,indent=2))
