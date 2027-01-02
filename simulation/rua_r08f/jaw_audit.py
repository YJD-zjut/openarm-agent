"""Closed-run cross-check of the lower reference against native state and control."""
import json
from pathlib import Path
import numpy as np
from .jaw_descent import LEAD,MAX_M_PER_MS,CLOSE,OPEN


def check(u,previous):
    """Independent scalar interpretation of the bounded legacy closing ramp."""
    assert u.ndim==2 and u.shape[1]==11 and len(u) and np.isfinite(u).all()
    assert np.allclose(np.diff(u[:,0]),.001,rtol=0,atol=1e-10)
    assert CLOSE<=previous<=OPEN
    gap=0.
    peak=0.
    for t,*joints,slide,raw,applied in u:
        assert 0<=slide<=OPEN and CLOSE<=raw<=OPEN
        command=max(previous-MAX_M_PER_MS,CLOSE)
        bound=max(slide-LEAD,min(slide+LEAD,command))
        rate=max(previous-MAX_M_PER_MS,min(previous+MAX_M_PER_MS,bound))
        expected=max(CLOSE,min(OPEN,rate))
        assert abs(applied-expected)<1.e-12
        peak=max(peak,abs(applied-previous))
        gap=max(gap,slide-LEAD-applied)
        previous=applied
    return dict(peak_step_m=peak,initial_or_transient_excess_m=gap,
                final_lead_m=float(u[-1,8]-u[-1,-1]))


def verify(path):
    path=Path(path)
    stages=json.loads((path/'stages.json').read_bytes())
    out=[]
    names=set()
    with np.load(path/'physics.npz',allow_pickle=False) as actual:
        t,q,ctrl=(actual[k] for k in ('time','qpos','ctrl'))
    for i,step in enumerate(stages):
        ref=step.get('slide_reference')
        if ref is None:
            assert step['label']!='lower' or 'finished_time' not in step
            continue
        name=f'lower-drive-{i}.npy'
        assert step['label']=='lower' and ref['trace']==name and step['slide_goal']==CLOSE
        assert ref['max_lead_m']==LEAD and ref['max_step_m']==MAX_M_PER_MS
        names.add(name)
        u=np.load(path/name,allow_pickle=False)
        result=check(u,ref['first_drive_m'])
        assert len(u)==ref['ticks'] and u[-1,-1]==ref['last_drive_m']
        assert u[0,0]==step['initial_time']
        if 'finished_time'in step:
            assert u[-1,0]+.001==step['finished_time']
        a,b=np.intersect1d(t,u[:,0],return_indices=True)[1:]
        assert np.array_equal(q[a,9:17],u[b,1:9])
        c,d=np.intersect1d(t,u[:,0]+.001,return_indices=True)[1:]
        assert np.array_equal(ctrl[c,15],u[d,-1])
        if len(u)>=10:
            assert len(c)>=len(u)//10 and len(a)>=len(u)//10
        out.append(dict(stage=i,ticks=len(u),samples=len(a),controls=len(c),
                        start_m=ref['first_drive_m'],end_m=ref['last_drive_m'],**result))
    assert {p.name for p in path.glob('lower-drive-*.npy')}==names
    return out
