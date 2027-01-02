"""New sealed controls. Only a developer-selected, previously offered alternative.

Replay verified components and measured waiting ticks in a new owner. No
live model credit, no old authorization ids and no continuation afterwards.
"""
import io
import json
import os
from pathlib import Path

import numpy as np
from PIL import Image
from .alignment_grasp import source,fixed_commands,solve,brief
from .carry_change_pair import solved_prefix


def alternative(data,rank):
    h,src,get,old,ticks=data
    seq=list(old)
    prior=json.loads((Path(__file__).parent/'F347/report.json').read_text())['cases'][0]
    turn,name,act,receipt=seq[-1]
    assert prior['source']=='336' and prior['operation']==5 and name=='execute_grasp_attempt'
    choices=prior['choices']
    used,=[r for r in choices if r['used']]
    assert used['key']==act['preview_id'] and used['border']['status']=='neighbor_before_or_with_target'
    remaining=sorted([r for r in choices if r['border']['status']=='target_only_in_sweep'],
                     key=lambda r:abs(r['yaw_deg']-used['yaw_deg']))
    # A declared offline intervention. Bind the new ticket using the
    # checked response of the very same preview request.
    chosen=remaining[rank]
    seq[-1]=(turn,name,dict(act,preview_id=chosen['key']),receipt)
    return (h,src,get,seq,ticks),prior,chosen


def verify(s,get,ev,prior,chosen):
    ops=json.loads(get('operations.json'))
    old=ops[-1]
    fresh=s.ops[-1]
    t=old['actual_before']['sim_time']
    assert fresh['operation_number']==old['operation_number']==5 and fresh['actual_before']['sim_time']==t
    org=old['observation_before']
    obs=fresh['observation_before']
    assert org==prior['snapshot'] and org!=obs
    camera={}
    for cam in ('d415','d435'):
        rgb=get(org+cam+'.png')
        new=(s.run/(obs+cam+'.png')).read_bytes()
        diff=abs(np.asarray(Image.open(io.BytesIO(rgb)),dtype=int)-
                 np.asarray(Image.open(io.BytesIO(new)),dtype=int))
        depth=get(org+cam+'.npy')==(s.run/(obs+cam+'.npy')).read_bytes()
        camera[cam]=dict(rgb_bytes_equal=rgb==new,depth_bytes_equal=depth,
            max_rgb_difference=int(diff.max()),differing_channels=int(np.count_nonzero(diff)),
            differing_pixels=int(np.count_nonzero(diff.any(axis=2))))
        assert depth
    assert json.loads(get(org+'.surfaces.json'))==json.loads((s.run/(obs+'.surfaces.json')).read_bytes())
    with np.load(io.BytesIO(get('physics.npz'))) as a,np.load(s.run/'physics.npz') as b:
        n=int((a['time']<=t+1e-8).sum())
        assert all(np.array_equal(a[k][:n],b[k][:n]) for k in ('time','qpos','qvel','ctrl'))
    record,=[r for r in ev['calls'] if r['i']==prior['turn'] and r['tool']=='prepare_grasp_preview']
    options=record['result']['options']
    assert [r['yaw_deg'] for r in options]==[x['yaw_deg'] for x in prior['choices']]
    selected,=[r for r in options if r['preview_id']==fresh['intent']['preview_id']]
    assert selected['yaw_deg']==chosen['yaw_deg'] and selected['preview_id']!=chosen['key']
    for x,r in zip(prior['choices'],options,strict=True):
        assert r['closing_sweep']['prediction']==x['border']['status']
    return dict(time=t,solves_each=solved_prefix(s,get,t),trace_rows=n,
                both_rgb_depth_identical=all(c['rgb_bytes_equal'] for c in camera.values()),
                camera=camera,patches_identical=True,options=options,developer_choice=selected)


def run(job,rank):
    package,prior,chosen=alternative(source('336'),rank)
    _,src,get,seq,_=package
    s,ev,timer,change=fixed_commands(job,'aware_record',package)
    return summarize(job,s,ev,timer.elapsed_ms,change,package,prior,chosen)


def summarize(job,s,ev,waited,change,package,prior,chosen):
    _,src,get,seq,_=package
    rt=list(map(json.loads,(s.run/'runtime.jsonl').read_text().splitlines()))
    assert rt[-1]['event']=='scheduler_closed' and not rt[-1]['unfinished']
    full=len(ev['calls'])==len(seq)
    matched=verify(s,get,ev,prior,chosen) if full else None
    physical={}
    if matched:
        for key,group in solve(s.run).items():
            g=[r for r in group if r['t']+1e-8>=matched['time']]
            if not g:continue
            w=brief(g)
            physical[key]={**{k:w[k] for k in ('peak_rise_mm','peak_xyz_shift_mm','both_sides_off_support_s',
                                                'xyz_first','xyz_last')},
                'pad_ticks':sum(bool(v['pad_pairs']) for v in g),
                'other_ticks':sum(bool(v['n_other']) for v in g),
                'last_1200_both_only':sum(v['pad_pairs']==2 and not v['table'] and
                                          not v['n_other'] for v in g[-1200:])}
    return dict(job=job.name,run=s.run.name,code=(job/'code').read_text().strip(),model_calls=0,
        source=src.name,components=len(ev['calls']),waited_ms=waited,locked=s.locked,
        change=change,matched=matched,physical=physical,
        alignments=[v for v in s.stages if v['label']=='alignment'],
        operations=[dict(status=r['status'],reason=r.get('reason'),stages=r['stages']) for r in s.ops],
        scope='OF336, fixed public decisions except final offered grasp. No agent inference or placement.')


if __name__=='__main__':
    job=Path(os.environ['R04_OUTPUT'])
    assert __debug__ and job.name=='R08OF350'
    print(json.dumps(run(job,1),indent=1,allow_nan=False))
