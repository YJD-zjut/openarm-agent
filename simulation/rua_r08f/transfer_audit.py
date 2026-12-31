"""Offline compare command response and *actual* uncoupled intervals. No model access."""
from itertools import groupby
from rua_r08f.release import read, lines, LOAD, TRACE, check
from pathlib import Path
from hashlib import sha256
import gzip,json,lzma,sys


def audit(tag,write=False):
    dest=Path('rua_r08f')/tag
    p=Path('runs')/json.loads((dest/'score.json').read_text())['boundary']['run']
    ev,ops=read(p)
    rows=lines(p/'evaluation/a11.jsonl')
    rc=ops[7]
    check(rc['start']==151 and rc['action']=='release','source')
    with gzip.open(p/LOAD) as f:
        data=f.read().splitlines(keepends=True)
    tr=(p/TRACE).read_bytes().splitlines(keepends=True)
    check(len(tr)*25==len(data) and len(tr)==ops[-1]['end'],'coverage')
    load=list(map(json.loads,data))[151*25:rc['end']*25]
    gaps=[]
    for absent,chunk in groupby(load,key=lambda x:not x['contacts']):
        items=list(chunk)
        if absent:
            gaps.append(dict(start_s=items[0]['solve_s'],end_s=items[-1]['post_s'],n=len(items)))
    actual=[r for r in rows if r['key'][0]==rc['receipt']['execution']]
    if write:
        side=[Path('runs/g-attempt-R08'+tag),Path('runs/r08-jobs/R08'+tag+'/log')]
        raw=sorted(x for x in p.rglob('*') if x.is_file())+side
        (dest/'originals.sha256').write_text(''.join(
            f"{sha256(x.read_bytes()).hexdigest()}  {x.relative_to('runs')}\n" for x in raw))
        proof=dict(audits=ops,events=ev,opening=actual,solves=load,terminal=rows[-1],
                   log=side[-1].read_text(),attempt=json.loads(side[0].read_text()))
        with lzma.open(dest/'boundary.json.xz','xt') as f:
            json.dump(proof,f,allow_nan=False)
        with lzma.open(dest/'boundary.json.xz','rt') as f:
            check(json.load(f)==proof,'boundary roundtrip')
    def h(x):return sha256(b''.join(x)).hexdigest()
    return dict(first151=h(tr[:151]),first157=h(tr[:157]),loads_through157=h(data[:157*25]),
                release_first=rc['receipt']['first'],worker_gaps=gaps,opening_steps=rc['end']-151,
                end=ops[-1]['end'],clock_s=(ev[-1]['wall_ns']-next(x['wall_ns'] for x in ev if 'wall_ns'in x))/1e9)


if __name__=='__main__':
    scores={t:audit(t,'--export' in sys.argv and t in ('F005','F006')) for t in ('F002','F004','F005','F006')}
    check(len({s['first151'] for s in scores.values()})==1,'physical prefix')
    for k in ('first157','loads_through157'):
        check(scores['F004'][k]==scores['F006'][k],k)
    print(json.dumps(scores,indent=2))
