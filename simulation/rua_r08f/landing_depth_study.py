"""F367. Independent transit reconstructions over the same exposures as F363."""
import gzip,json,os
from io import BytesIO
from pathlib import Path
from time import monotonic_ns
import numpy as np
from .carry_pixels_study import TAGS,inputs,inspect,frame,pixels
from .landing_depth import LandingDepth


def observe(tag):
    h,d,get=inputs(tag)
    original=inspect(tag)
    stages=json.loads(get('stages.json'))
    ops=json.loads(get('operations.json'))
    active={a['sample']['evidence_id'] for a in map(json.loads,get('runtime.jsonl').splitlines())
            if a['event']=='landing_sample'}
    rows=[]
    for r in original['rows']:
        if not r['views']:continue
        i=r['operation']-1
        op=ops[i]
        leg,=[s for s in stages if s['label']=='carry' and s['initial_time']==r['time_s']]
        sid=op['observation_before']
        f,at=frame(d,sid)
        assert at==r['time_s'] and op['attempt_id']==r['attempt']
        t=monotonic_ns()
        branch=LandingDepth.bind(get,d.name,ops[:i],stages,f,sid,at,leg['initial_tcp'],leg['nominal_tcp'])
        a=dict(operation=i+1,at=at,xy=r['xy'],anchor=sid,samples=[],bound=branch is not None,
               bind_ms=(monotonic_ns()-t)*1.e-6)
        rows.append(a)
        for v in r['views']:
            key,now=v['evidence_id'],v['sim_s']
            p,m=pixels(d,key)
            t=monotonic_ns()
            q=branch.observe(p,key,now,m['T_base_tcp']) if branch else None
            a['samples'].append(dict(key=key,at=now,active=key in active,original=v['status'],
                        new=q,ms=(monotonic_ns()-t)*1.e-6))
    assert active=={x['key']for a in rows for x in a['samples'] if x['active']}
    return dict(tag=tag,run=d.name,rows=rows)


def independent(r):
    _,d,get=inputs(r['tag'])
    assert d.name==r['run']
    stamps={round(w['at']*1000):{} for a in r['rows']for w in [a,*a['samples']]}
    with gzip.GzipFile(fileobj=BytesIO(get('solve.jsonl.gz'))) as data:
        for raw in data:
            p=json.loads(raw)
            t=round(p['solve_s']*1000)
            if t not in stamps:continue
            assert p['target'] not in stamps[t] and p['run']==d.name
            c=p['contacts']
            stamps[t][p['target']]=dict(xyz=p['xyz_m'],table=any(x['role']=='table' for x in c),
                                pads=len({tuple(x['body'])for x in c if x['role']=='hand'}))
    for a in r['rows']:
        first=stamps[round(1000*a['at'])]
        for w in a['samples']:
            items=stamps[round(1000*w['at'])]
            assert len(items)==len(first)==2
            for name,k in items.items():
                k.update(distance_xy_mm=1000*float(np.linalg.norm(np.subtract(k['xyz'][:2],a['xy']))),
                    travel_mm=1000*float(np.linalg.norm(np.subtract(k['xyz'],first[name]['xyz']))))
            w['audit_only']=items


if __name__=='__main__':
    job=Path(os.environ['R04_OUTPUT'])
    assert __debug__ and job.name=='R08OF367'
    runs=[]
    for tag in TAGS+('F366',):
        r=observe(tag)
        independent(r)
        (job/(tag+'.json')).write_text(json.dumps(r,allow_nan=False))
        runs.append(r)
    print(json.dumps(dict(job=job.name,code=(job/'code').read_text().strip(),runs=runs,model_calls=0,
        scope='No motion. Compare D415 complete patch and partial depth conflicts, then append '
              'physical distances independently. Do not turn failed observation into clearance.'),
        allow_nan=False,indent=1))
