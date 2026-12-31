"""Offline R08-F counterfactuals. Do not import into agent or controller."""
from pathlib import Path
import json
import os
import sys
import numpy as np
from model import axes, table, half
from backend import put
from rua_r08m.effects import solve, brief, read
from .upstream import sha


def compare(original, experiment):
    origin=read(experiment/'origin.json')
    assert sha(original/'operations.json')==origin['ops_sha']
    run=Path('runs')/origin['run']
    before=read(original/'operations.json')[origin['requested_operation']-1]
    start=before['actual_before']['sim_time']
    after=read(run/'operations.json')[-1]
    with np.load(run/'physics.npz',allow_pickle=False) as new, np.load(original/'physics.npz',allow_pickle=False) as old:
        n=int((old['time']<=start).sum())
        assert n>0 and all(np.array_equal(new[k][:n],old[k][:n]) for k in ('time','qpos','qvel','ctrl'))
    route,=run.glob('route-*.json')
    plan=read(route)
    target=plan['result']
    assert target['plan_id']==after['intent']['plan_id']
    assert after['goal_tcp']==target['goal_tcp_base_m'] and all(
        before['intent'][k]==v for k,v in target['request'].items())
    for k in ('joint_state','tcp_pose','sim_time'):
        assert after['actual_before'][k]==before['actual_before'][k]
    groups=solve(run)
    summary={}
    for name,g in groups.items():
        # Check all native solves, not only named stages or sampled endpoints.
        w=[v for v in g if v['t']>=start-1.e-8]
        assert abs(w[0]['t']-start)<1.e-8 and abs(w[-1]['post']-after['actual_after']['sim_time'])<1.e-8
        summary[name]=z=brief(w)
        z.update(bilateral_air_rows=sum(v['pad_pairs']>=2 and not v['table'] and not v['n_other'] for v in w),
                 with_table_rows=sum(bool(v['table']) for v in w),
                 local_margins_mm=(1000*(half[:2]-np.abs((axes.T@(np.asarray(w[-1]['xyz'])-table))[:2]))).tolist())
        print(name,z['net_xy_mm'],z['bilateral_air_rows'],len(w),z['local_margins_mm'],flush=True)
    return dict(**origin,witness_source=read(experiment/'request')['source'],n_identical_physics_rows=n,
                route=plan,operation=after,initial_refusal=before['reason'],physical=summary,
                margin_scope='Signed distance from projected object center to table sides along local x,y. Not placement clearance.',
                guard_scope='Simulated original guards. Physical channels offline only.',
                files={str(f.relative_to(run)):dict(sha256=sha(f),bytes=f.stat().st_size)
                       for f in sorted(run.rglob('*')) if f.is_file()})


if __name__=='__main__':
    for job in map(Path,sys.argv[2:]):
        put(Path(os.environ['R04_OUTPUT'])/(job.name+'.json'),compare(Path(sys.argv[1]),job))
