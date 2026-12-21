"""Independent post-run matching, not a controller or replacement success predicate."""
import gzip,json,sys
from pathlib import Path
import numpy as np
from r03g_ledger import audit
from r01_a11_score import SIDE,assess

def read(tag):
    p=Path('r03c_data')/tag
    meta=audit(tag,False)
    samples=list(map(json.loads,gzip.open(p/'a11.jsonl.gz')))
    loads=list(map(json.loads,gzip.open(p/'evaluation/loads.jsonl.gz')))
    frames=(p/'evaluation/trace.jsonl').read_bytes().splitlines()
    assert len(frames)==meta['steps'] and len(loads)==len(frames)*25
    return p,meta,samples,loads,frames


def grade(tag):
    p,meta,samples,loads,frames=read(tag)
    assert frames[:131]==read('R04S101')[-1][:131]
    if tag=='R04S122':
        pre=read('R04S121')
        n=next(i['end'] for i in map(json.loads,(pre[0]/'control/audit.jsonl').read_bytes().splitlines()) if i['start']>131 and i['action']=='carry')
        assert frames[:n]==pre[-1][:n]
    logs=list(map(json.loads,(p/'control/audit.jsonl').read_bytes().splitlines()))
    terminal=[i for i in samples if i['terminal']]
    assert len(terminal)==len(logs)
    seq=[]
    for r,s in zip(logs,terminal):
        if r['end']<131:continue
        o=s['objects']['19']
        time=loads[25*r['end']-1]
        force=np.zeros((2,3))
        for c in time['contacts']:
            if c['role']=='hand':
                partner=next(b for b in c['body'] if b!=19)
                if partner in SIDE:force[SIDE[partner]]+=c['force_N']
        seq.append(dict(step=r['end'],action=r['action'],stop=r['receipt']['status'],
                        first=r['receipt']['first'],target_m=o['xyz'],tcp_m=s['tcp'],
                        support=o['links'],contact_sides=sorted({SIDE[a] for a,b,ok in s['fingers'] if b==19 and ok}),
                        force_last_solve_N=force.tolist(),relative_m=o['rel']))
    verified=all(not r['errors'] and not r['error'] and r['receipt']['status']=='segment_finished' for r in logs)
    return dict(ledger=meta,segments=seq,hold=assess(samples[samples.index(terminal[0]):],'19') if verified else None)


if __name__=='__main__':
    if not __debug__:raise RuntimeError()
    print(json.dumps({tag:grade(tag) for tag in sys.argv[1:]},indent=2))
