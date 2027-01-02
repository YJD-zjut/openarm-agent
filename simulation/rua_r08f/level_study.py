"""Frozen observed map comparisons. No actor, no dispatch, no new dynamics."""
from time import monotonic
from pathlib import Path
import json,os
from model import make
from .gap_audit import records
from .level_sample import propose,usable
from .observed_sweep import preview
from .observed_audit import data
from .support_audit import neighbors


def study(tag):
    h,d,get=records(tag)
    ops=json.loads(get('operations.json'))
    steps=json.loads(get('stages.json'))
    for f in ('layout.json','physics.npz'):get(f)
    model=make(json.loads(get('config.json')))
    result=[]
    for _,_,call,c,row in data(tag):
        receipt=c['result']
        k=receipt['operation_number']
        op=ops[k-1]
        assert receipt['support_map']==row['view'] and row['view']['checked']==15
        wrist=op['alignment']['estimate']['d435']
        close,=[s for s in steps if s['label']=='close' and
                op['actual_before']['sim_time']<=s['initial_time']<op['actual_after']['sim_time']]
        counts=[]
        def sample(patch,span):
            counts.append(int(usable(patch,span).sum()))
            return propose(patch,span)
        tick=monotonic()
        test=preview(d,c['id'],receipt,close,wrist,proposal=sample)
        elapsed=monotonic()-tick
        # Independently compare both neighboring latch samples only after
        # all candidate generation. No later actual XY is supplied.
        both=[row['view']['rows'],test['rows']]
        points=[v[:2] for group in both for v in group]
        ref=close['plane_reference']
        pairs=list(neighbors(d,model,op['actual_after'],ref['observed_height_m'],
                             ref['estimated_offset_m'],points))
        def annotated(r):
            i=points.index(r[:2])
            a,b=[v['checks'][i]['hit'] for v in pairs]
            return dict(xy=r[:2],level=r[4],raised=r[5],unknown=r[6],box=r[-1],
                        prior_latch=a,later_latch=b)
        base,sampled=[[annotated(v) for v in group] for group in both]
        assert all(z['raised']==z['unknown']==0 for z in sampled)
        result.append(dict(op=k,attempt=op['attempt_id'],source=test['source'],
            original=base,sampled=sampled,level_pixels=counts[0],
            checked=[row['view']['checked'],test['checked']],seconds=[row['compute_s'],elapsed]))
    return dict(tag=tag,run=d.name,cases=result)


if __name__=='__main__':
    job=Path(os.environ['R04_OUTPUT'])
    assert __debug__ and job.name=='R08OF355'
    runs=[]
    for tag in ('351','352','321','322','324','330','332','336','337'):
        r=study(tag)
        (job/(tag+'.json')).write_text(json.dumps(r,indent=1,allow_nan=False))
        runs.append(r)
    print(json.dumps(dict(job=job.name,code=(job/'code').read_text().strip(),runs=runs,model_calls=0,
        scope='Visible level window from one exposure after lift. Both paired checks use neighboring '
              'archived physical states, not a success label or permission.'),indent=1,allow_nan=False))
