"""Independent post-run readback of conditional contact vs all solver samples.

No import of the candidate guard. Never called by a controller or a model.
"""
import gzip
from io import BytesIO
import json
from pathlib import Path
from math import dist
import numpy as np

from rua_r08m.effects import read
from .gap_audit import records


def consequences(p):
    by_attempt={}
    for path in p.glob('post-release-*.json'):
        x=read(path)
        assert path.stem=='post-release-'+x['operation'] and x['operation'] not in by_attempt
        by_attempt[x['operation']]=x
    if not by_attempt:
        return []
    stages=read(p/'stages.json')
    rows=[]
    for op in read(p/'operations.json'):
        key=op['attempt_id']
        if key not in by_attempt:
            continue
        g=by_attempt.pop(key)
        assert op['tool']=='place_on_support' and op['actual_before']['sim_time']<g['start_s']
        a=g['start_s']
        b=op['actual_after']['sim_time']
        vertical=[v for v in stages if v['label']=='withdraw_vertical' and v['initial_time']==a]
        if not vertical:
            assert op['status']=='stopped' and g['samples']==0
            rows.append(dict(attempt=key,status=op['status'],before_motion=True))
            continue
        seg,=vertical
        end=seg.get('finished_time',b)
        gseq=g['events']
        hands=[]
        intervals=[]
        xyz=[]
        t0=None
        no_table=0
        foreign=0
        peak=0.
        drift=[]
        with gzip.open(p/'solve.jsonl.gz') as f:
            for r in map(json.loads,f):
                if r['target']!=g['target'] or r['solve_s']<a-1e-8 or r['solve_s']>=b-1e-8:
                    continue
                assert r['run']==p.name
                if xyz:
                    assert abs(r['solve_s']-previous)<1e-8
                previous=r['post_s']
                xyz.append(r['xyz_m'])
                if t0 is None:
                    t0=r['tcp_m']
                tf=r['tcp_m']
                h=[c for c in r['contacts'] if c['role']=='hand']
                no_table+=int(not any(c['role']=='table' and c['force_N'] is not None for c in r['contacts']))
                foreign+=int(any(c['role']=='other' for c in r['contacts']))
                if h:
                    force=sum(float(np.linalg.norm(c['force_N'])) for c in h if c['force_N'] is not None)
                    peak=max(peak,force)
                    hands.append([r['post_s'],force])
                    if not intervals or abs(intervals[-1][1]-r['solve_s'])>1e-8:
                        intervals.append([r['solve_s'],r['post_s']])
                    else:
                        intervals[-1][1]=r['post_s']
                if r['solve_s']>=b-.45-1e-8:
                    drift.append(r['xyz_m'])
        assert abs(previous-b)<1e-8 and abs(b-a-len(xyz)*.001)<1e-8
        if g['eligibility'] and op['status']=='completed':
            assert len(hands)==g['contact_samples']==len(gseq)
            assert all(y[0]<=end+1e-8 for y in hands)
            assert not g['failure'] and g['samples']==round((end-a)*1000)
            for y,z in zip(hands,gseq,strict=True):
                assert abs(y[0]-z['post_s'])<1e-8 and abs(y[1]-z['force_N'])<1e-10
        mm=np.subtract(xyz,xyz[0])*1000
        rows.append(dict(attempt=key,status=op['status'],eligibility=g['eligibility'],
                 failure=g['failure'],start_s=a,vertical_end_s=end,end_s=b,
                 samples=len(xyz),contact_ms=len(hands),episodes=len(intervals),peak_pad_force_N=peak,
                 no_table_ms=no_table,foreign_ms=foreign,max_shift_mm=float(np.linalg.norm(mm,axis=1).max()),
                 end_shift_mm=float(np.linalg.norm(mm[-1])),tcp_delta_from_release_mm=1000*dist(t0,tf),
                 terminal_450ms_excursion_mm=max((1000*dist(x,xyz[-1]) for x in drift),default=None)))
    assert not by_attempt
    return rows


def control(n):
    r=read(Path(f'rua_r08f/F{n}/report.json'))
    p=Path('runs',r['run'])
    h,old,get=records(r['source_tag'])
    ops=read(p/'operations.json')
    prev=json.loads(get('operations.json'))
    assert not r['isolated'] and old.name==r['source'] and ops[-1]['status']==r['status']
    assert len(ops)==len(prev) and all(
         a['tool']==b['tool'] and a['attempt_id']!=b['attempt_id']
         for a,b in zip(ops,prev,strict=True))
    assert h['job']=='R08OF'+r['source_tag']
    observed=consequences(p)
    check={}
    start=next(y['initial_time'] for y in json.loads(get('stages.json')) if y['label']=='withdraw_vertical')
    with np.load(p/'physics.npz') as a,np.load(BytesIO(get('physics.npz'))) as b:
        for label,until in [('release',start),('shared',min(a['time'][-1],b['time'][-1]))]:
            i=int(np.sum(a['time']<=until+1e-8))
            j=int(np.sum(b['time']<=until+1e-8))
            assert i==j>0
            check[label]=dict(rows=i,identical=all(np.array_equal(a[k][:i],b[k][:i])
                                         for k in ('time','qpos','qvel','ctrl')))
    return dict(source=r['source_tag'],job=r['tag'],code=r['code'],status=r['status'],stop=r['reason'],
                check=check,periods=observed,other_shift_mm=r['physical']['block1']['peak_xyz_shift_mm'])


if __name__=='__main__':
    import sys
    assert __debug__
    print(json.dumps([control(int(n)) for n in sys.argv[1:]],indent=1,allow_nan=False))
