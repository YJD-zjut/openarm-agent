"""Observer only. Physical evidence by actual instruction boundary, not response grade."""
import os
import sys
import json
import math
from pathlib import Path
from itertools import product

import numpy as np
from scipy.spatial import ConvexHull
from scipy.spatial.transform import Rotation

from model import axes, table
from .effects import read, solve, brief


def cross(a, b):
    return a[0]*b[1]-a[1]*b[0]


def area(p):
    if len(p)<3:
        return 0.
    return abs(sum(cross(p[i-1], v) for i,v in enumerate(p)))/2.


def overlap(subject, clip):
    # Sutherland-Hodgman, CCW hulls in the table tangent plane.
    p = list(subject)
    for i, b in enumerate(clip):
        a = clip[i-1]
        out = []
        for j, end in enumerate(p):
            start = p[j-1]
            h0, h1 = (cross(b-a, q-a) for q in (start,end))
            if (h0>=0)!=(h1>=0):
                out.append(start+(end-start)*(h0/(h0-h1)))
            if h1>=0:
                out.append(end)
        p = out
    return area(p)


def footprint(state, shape):
    kind, size = shape
    assert kind=='box'
    R = Rotation.from_quat(np.roll(state[3:7],-1)).as_matrix()
    v = np.array(list(product([-1,1],repeat=3))) * (np.array(size)/2)
    points = ((state[:3]-table+v@R.T)@axes)[:,:2]*1000.
    return points[ConvexHull(points).vertices]


def pair(start, end):
    a,b = area(start),area(end)
    x=overlap(start,end)
    assert a*b>0 and 0<=x<=min(a,b)+1.e-6 and abs(x-overlap(end,start))<1.e-6
    return dict(start_mm2=a,end_mm2=b,intersection_mm2=x,share_of_start=x/a,iou=x/(a+b-x))


def window(run):
    cfg,layout,ops=(read(run/(name+'.json')) for name in ('config','layout','operations'))
    groups=solve(run)
    assert set(layout)==set(groups)
    end=next(iter(groups.values()))[-1]['post']
    boundary=sorted((read(p) for p in run.glob('*.followup.json')),key=lambda o:o['after_turn'])
    assert all(x['run_id']==run.name for x in boundary)
    if (run/'events.json').exists():
        ev=read(run/'events.json')
        assert boundary==ev.get('research_followups',[])
        role='model'
    else:
        # Registered two-object feasibility witness, no model or instruction switch.
        assert cfg['case']=='R08-separated-west' and len(ops)==4 and ops[1]['tool']=='place_on_support'
        boundary=[dict(sim_s=ops[1]['actual_after']['sim_time'],operation_number=2)]
        role='developer'
    markers=[.45]+[x['sim_s'] for x in boundary]+[end]
    counts=[0]+[x['operation_number'] for x in boundary]+[len(ops)]
    assert markers==sorted(markers) and counts==sorted(counts)
    with np.load(run/'physics.npz',allow_pickle=False) as traces:
        clock,q=traces['time'],traces['qpos']
    assert (np.diff(clock)>0).all()
    def anchor(t):
        i=np.searchsorted(clock,t+1.e-8,side='right')-1
        assert i>=0
        return i
    rows=[]
    for j,(lo,hi) in enumerate(zip(markers,markers[1:])):
        i,k=anchor(lo),anchor(hi)
        cut=ops[counts[j]:counts[j+1]]
        for op in cut:
            assert lo-1.e-8<=op['actual_before']['sim_time']<=op['actual_after']['sim_time']<=hi+1.e-8
        row=dict(start_s=lo,end_s=hi,advanced_s=hi-lo,objects={},
                 attempts=[dict(id=o['attempt_id'],status=o['status'],partial=o['partial'],tool=o['tool'],
                                reason=o.get('reason')) for o in cut],
                 sampled_s=[float(clock[i]),float(clock[k])],
                 sample_lag_ms=[float(1000*(t-clock[z])) for t,z in ((lo,i),(hi,k))])
        for name,addr in layout.items():
            shape=cfg['shapes09'][int(name.removeprefix('block'))]
            start,last=(q[z,addr:addr+7] for z in (i,k))
            f,g=footprint(start,shape),footprint(last,shape)
            subset=[x for x in groups[name] if lo-1.e-8<=x['t']<hi-1.e-8]
            assert len(subset)==round((hi-lo)*1000)
            metrics=brief(subset) if subset else None
            disp=((last[:3]-start[:3])@axes)*1000
            row['objects'][name]=dict(
                solver=metrics, sampled_start=start.tolist(),sampled_end=last.tolist(),
                table_translation_mm=disp.tolist(),planar_mm=math.hypot(*disp[:2]),
                footprint=pair(f,g))
        rows.append(row)
    return dict(run=run.name,role=role,boundaries=boundary,windows=rows,
        scope='Per interval: solver pre-step samples in [lo,hi); footprints from all eight corners at last stored '
        'pose at or before boundaries (lag shown). No advance is no new dwell evidence. '
        'Overlap measures prior occupancy, not a binary grade. No end-pose assumption beyond last sample.')


if __name__=='__main__':
    rect=np.array([[0.,0.],[4.,0.],[4.,3.],[0.,3.]])
    for offset,expected in [([0,0],1),([2,0],.5),([4,0],0),([0,-5],0)]:
        assert pair(rect,rect+offset)['share_of_start']==expected
    for arg in sys.argv[1:]:
        result=window(Path(arg))
        out=Path(os.environ['R04_OUTPUT'])/(result['run']+'.windows.json')
        out.write_text(json.dumps(result,indent=2,allow_nan=False))
        for row in result['windows']:
            print(result['role'],round(row['advanced_s'],4),
                  {k:(round(x['planar_mm'],3),round(x['footprint']['share_of_start'],4))
                   for k,x in row['objects'].items()})
