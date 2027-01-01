"""Closed evidence only. A raw post-stop sample never replaces an unverified receipt."""
import gzip
import json
from pathlib import Path
from .approach_review import sealed
from .episode_check import run_dir, check, lines
from rua_r05.placement_windows import placement


def record(tag):
    base=Path('rua_r08f')/tag[1:]
    d=run_dir(tag)
    path=sealed(d,base)
    ops=lines(path('control/audit.jsonl'))
    end=ops[-1]
    boundaries=lines(path('evaluation/boundary.jsonl'))
    check(all(x['receipt']==y['receipt'] for x,y in zip(ops,boundaries,strict=True)),'receipt copy')
    r=end['receipt']
    check(r['status']=='unknown' and end['action']=='release' and
          r['first']['reason']=='release support lost','only unverified opening')
    h=lines(path(next(d.glob('?'*32+'.jsonl')).name))
    key=r['execution']
    i,=[j for j,e in enumerate(h) if e['kind']=='dispatch' and e['execution']==key]
    check(not any(e['kind']=='dispatch'for e in h[i+1:]) and h[-1]['unknown'],'no writes')
    trace=lines(path('evaluation/a11.jsonl'))
    stops=[i for i,s in enumerate(trace) if s['terminal']]
    check(len(stops)==len(ops) and ops[-2]['end']==end['start'] and
          ops[-2]['receipt']['status']=='segment_finished','last verified')
    prefix=placement(trace[stops[0]:stops[-2]+1],19)
    rows=trace[stops[-2]+1:stops[-1]]
    with gzip.open(path('evaluation/loads.jsonl.gz')) as f:
        loads=list(map(json.loads,f))[end['start']*25:]
    checks=[]
    for s,x in zip(rows,loads,strict=True):
        check(x['target']=='19' and abs(x['solve_s']-s['time'])<1e-8 and s['key'][0]==key,'alignment')
        obj=s['objects']['19']
        checks.append(dict(index=s['index'],solve=x['solve_s'],post=x['post_s'],
            present=bool(x['contacts']),finger_count=len(s['fingers']),
            links=obj['links'],gap_mm=1000*obj['clearance'],error=s.get('error')))
    empty=[v for v in checks if not v['present']]
    return dict(run=d.name,pre_release=prefix,pre_table=ops[-2].get('table_phases'),
                cmd=end['cmd'],raw_error=end['errors'],execution=key,receipt=r,
                no_contact=empty,solves=len(loads),
                final_subsample=checks[-1],further_dispatches=0,
                scope='Offline slot 19 only. No final physical stop, authorized replay or completed task inferred.')


if __name__=='__main__':
    print(json.dumps(record('SF094'),allow_nan=False,indent=1))
