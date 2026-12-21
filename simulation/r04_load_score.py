"""Read actual signed table/hand reactions, with no inference from gripper state."""
from pathlib import Path
import gzip, json, sys
import numpy as np
from r03d_place_score import score


def metrics(tag):
    d=Path('r03c_data')/tag
    trace=list(map(json.loads,gzip.open(d/'evaluation/loads.jsonl.gz')))
    cmds=list(map(json.loads,(d/'control/audit.jsonl').read_bytes().splitlines()))
    assert len(trace)==cmds[-1]['end']*25
    down=next(i for i,c in enumerate(cmds) if (c['cmd'] or {}).get('until_support'))
    a=cmds[down]['start']*25
    op=next((c for c in cmds[down:] if c['cmd'].get('grip')==-1),None)
    b=op['start']*25 if op else len(trace)
    result=dict(tag=tag,first_lower=cmds[down]['start'],open_at=b//25 if op else None)
    for k,rows in [('lower',trace[a:b]),('open',trace[b:op['end']*25] if op else []),
                   ('after',trace[op['end']*25:] if op else [])]:
        if not rows:continue
        x=np.array([r['solve_z_N'] for r in rows])
        assert np.isfinite(x).all()
        hits=np.flatnonzero(x[:,1]>0)
        result[k]=dict(samples=len(x),positive_table=len(hits),peak_table_N=x[:,1].max(),
                       peak_down_hand_N=max(0.,-x[:,0].min()),last_table_N=x[-1,1],
                       last_hand_N=x[-1,0],first_contact_vz=rows[hits[0]]['pre_vz'] if len(hits) else None)
    result['physical']=score(tag)
    return result


if __name__=='__main__':
    print(json.dumps([metrics(t) for t in sys.argv[1:]],indent=2,allow_nan=False))
