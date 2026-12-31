"""Reconcile paired lower references and both objects after execution.

Offline use only. Do not join across runs by mutable snapshot/plan keys.
Volumes, peaks and tail intervals are diagnostics, never operating thresholds.
"""
import os
from pathlib import Path
import sys
import numpy as np
from backend import put
from rua_r08m.effects import read,solve
from .upstream import sha


def matched(a,b,cut):
    with np.load(a/'physics.npz',allow_pickle=False) as x,np.load(b/'physics.npz',allow_pickle=False) as y:
        n=int(np.count_nonzero(x['time']<cut-1e-9))
        assert n and all(np.array_equal(x[k][:n],y[k][:n]) for k in ('time','qpos','qvel','ctrl'))
        return n


def compare(jobs,work):
    reference=None
    records=[]
    for key in work:
        j=jobs/key
        reg=read(j/'registration.json')
        run=Path('runs')/reg['run']
        assert not reg['policy_inference']
        raw=read(run/'stages.json')
        effects=read(j/'effects.json')
        assert effects['run']==run.name
        l=[(i,g) for i,g in enumerate(raw) if g['label']=='lower']
        if reference is None:
            reference=(reg,run,l[0][1]['initial_time'])
        v,base,at=reference
        assert reg['cfg']==v['cfg'] and reg['xy']==v['xy'] and l[0][1]['initial_time']==at
        n=matched(run,base,at)
        groups=solve(run)
        stages=[]
        for i,g in l:
            start=g['initial_time']
            stop=g.get('finished_time',float('inf'))
            close=next(x for x in raw[:i][::-1] if x['label']=='close')
            withdraw=next((x for x in raw[i+1:] if x['label']=='withdraw'),{})
            after=next((x for x in raw[i+1:] if x['label']=='release'),{})
            for name,stream in groups.items():
                window=[w for w in stream if start<=w['t']<stop]
                if not any(x['pad_pairs'] for x in window):
                    continue
                desk=[x for x in window if x['table']]
                touch=desk[0]['t'] if desk else None
                mins=[x['min_gap_mm']for x in desk]
                metric=effects['objects'][name]
                lo=after.get('finished_time')
                hi=withdraw.get('finished_time')
                contact=[x for x in stream if lo is not None and x['t']>=lo]
                distances=[1000*np.linalg.norm(np.asarray(x['tcp'])-np.asarray(x['xyz'])) for x in contact
                           if hi is not None and x['t']<=hi]
                last=metric['end']
                stages.append(dict(stage_index=i,target=name,sim_s=start,span_ms=g['duration_ms'],
                    timing=g.get('retiming'),ref=close.get('plane_reference'),
                    touch_s=touch,maximum_compression_mm=-min(mins) if mins else None,
                    first_touch_to_last_solved_ms=1000*(window[-1]['t']-touch) if touch is not None else None,
                    clearance_returned_after_first_touch=sum(1 for x in window
                        if touch is not None and x['t']>touch and not x['table']),
                    table_peak_vertical_N=max(x['table_z_N'] for x in window),
                    commanded_end_q=g['q_goal'],peak_tracking_rad=g['peak_joint_tracking_rad'],
                    confirmed_release_stage=lo is not None,confirmed_withdraw_stage=hi is not None,
                    hand_object_distance_change_mm=distances[-1]-distances[0] if distances else None,
                    solved_after_release=len(contact),after_release_with_hand=sum(bool(x['pad_pairs']) for x in contact),
                    after_release_without_table=sum(not x['table'] for x in contact),
                    after_release_drift_mm=max([1000*np.linalg.norm(np.asarray(x['xyz'])-np.asarray(last['xyz']))
                                                for x in contact],default=None)))
        row=dict(job=key,run=run.name,prefix_matches=n,first_descent_t=at,xy=reg['xy'],stages=stages,
                 mono_dependencies=['FK at close','table model'] if any(x['ref'] for x in stages) else None,
                 operations=effects['operations'],solve_steps=effects['all_solve_steps'],
                 objects={k:{t:v[t] for t in ('net_xy_mm','peak_rise_mm','peak_xyz_shift_mm',
                     'both_sides_off_support_s','min_table_gap_mm','table_only_tail_s','tail_drift_from_end_mm')}
                     for k,v in effects['objects'].items()},
                 sha={f:sha(run/f) for f in ('physics.npz','stages.json','operations.json','solve.jsonl.gz')})
        records.append(row)
        print(key,n,[(x['target'],round(x['maximum_compression_mm'] or 0,4),
              round(x['table_peak_vertical_N'],3),x['confirmed_withdraw_stage'],
              x['after_release_with_hand']) for x in stages],flush=True)
    return records


if __name__=='__main__':
    j=Path(sys.argv[1])
    shift=compare(j,['M01-R08A4/shift-SimpleBody','M01-R08A4/shift-SupportBody',
                   'M01-R08A5/shift-ContactClock','M02-R08F21/shift-Plane','M02-R08F23/shift-Smooth'])
    west=compare(j,['M01-R08A12','M02-R08F22','M02-R08F24'])
    put(Path(os.environ['R04_OUTPUT'])/'placement.json',dict(shift=shift,west=west,
        scope='Developer operations, not autonomous; equal prefix through last recorded sample before first descent. '
              'Second west operation shares the world, not the initial state of another run. '
              'Contact pairs and solver forces remain offline. SI units except where noted.'))
