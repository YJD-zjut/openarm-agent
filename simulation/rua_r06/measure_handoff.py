"""Post-exit only. No body permission or stopped-state classifier."""
import json
import sys
from hashlib import sha256
from pathlib import Path
import numpy as np
from rua_r06.monitor_witness_score import score
from rua_r06.reconcile import check,lines


def measure(root):
    original=score(root)
    check(original['reason']=='visual_revocation' and original['end']==110,'brake')
    events=lines(next(root.glob('?'*32+'.jsonl')))
    ops=lines(root/'control/audit.jsonl')
    samples=lines(root/'evaluation/a11.jsonl')
    outcomes=[]
    for name in ('monitor_witness_outcome','maintenance_outcome','monitor_witness_successor'):
        event,=[e for e in events if e['kind']==name]
        outcomes.append(event)
    check([o['receipt']['execution'] for o in ops[-3:]]==[e['result']['execution'] for e in outcomes],'order')
    check(ops[-2]['cmd']['hold_steps']==10 and ops[-2]['start']==110 and ops[-2]['end']==120,'hold')
    stale,=[e for e in events if e['kind']=='receipt' and e['call_id']=='stale']
    check(outcomes[1]['wall_ns']<stale['wall_ns']<outcomes[2]['wall_ns'] and
          stale['result']['dispatched'] is False and stale['result']['status']=='not_started','stale')
    index={e['id']:e for e in events}
    check(not any(e['kind']=='dispatch' and (index[index[e['execution']]['decision']]['intent']['call_id']=='stale' or
              outcomes[1]['wall_ns']<e['wall_ns']<stale['wall_ns']) for e in events),'stale write')
    trace=(root/'evaluation/trace.jsonl').read_bytes().splitlines(keepends=True)
    out=[]
    for e in outcomes:
        key=e['result']['execution']
        rows=[x for x in samples if x['key'][0]==key]
        i=next(i for i,x in enumerate(samples) if x is rows[0])
        start=samples[i-1]
        check(start['terminal'] and rows[-1]['terminal'] and not any(x['error'] for x in rows),'coverage')
        pos=np.array([x['objects']['19']['xyz'] for x in [start]+rows])
        out.append(dict(event=e['kind'],end=e['current']['steps'],samples=len(rows),
            elapsed_s=rows[-1]['time']-start['time'],min_clearance_mm=1000*min(x['objects']['19']['clearance'] for x in rows),
            tcp_speed_end_mm_s=1000*np.linalg.norm(e['current']['grip_site_velocity_world_m_s']),
            tcp_delta_mm=((np.array(rows[-1]['tcp'])-start['tcp'])*1000).tolist(),
            target_delta_mm=((pos[-1]-pos[0])*1000).tolist(),
            max_target_displacement_mm=1000*np.max(np.linalg.norm(pos-pos[0],axis=1))))
    return dict(run=root.name,prefix_sha256=sha256(b''.join(trace[:110])).hexdigest(),stale=stale['result'],windows=out)


if __name__=='__main__':
    print(json.dumps(measure(Path(sys.argv[1])),indent=2))
