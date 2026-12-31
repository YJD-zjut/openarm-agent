"""Offline only. What would returning to the measured closing plane mean?

No fitting to solver events. Geometry is evaluated separately from the
per-step MuJoCo record. First plane crossing is not a release permission.
"""
import os
import sys
from pathlib import Path
import math
import numpy as np
from backend import put
from model import table,axes,half
from rua_r08m.effects import read, solve, support
from .upstream import sha


def compare(path):
    raw=path/'stages.json'
    stages=read(raw)
    groups=solve(path)
    result=[]
    source=None
    for i,stage in enumerate(stages):
        if stage['label']=='close' and 'actual_tcp' in stage:
            source=stage
        if stage['label']!='lower' or source is None:
            continue
        T=np.array(source['actual_tcp'])
        contact=support(T[:3,3])
        plan=np.array(stage['nominal_tcp'])
        # Determine which physical witness actually interacts with a finger
        # inside this segment. This is never supplied to the control path.
        t0=stage['initial_time']
        t1=stage.get('finished_time',np.inf)
        streams={k:[v for v in g if t0-1e-8<=v['t']<t1-1e-8] for k,g in groups.items()}
        for k,g in streams.items():
            if not any(w['pad_pairs'] for w in g):
                continue
            def gap(w):
                return support(w['tcp'])-contact
            def row(w):
                if w is None:
                    return None
                return dict(t=w['t'],tcp_gap_from_close_mm=gap(w),
                    table_pairs=w['table'],normal_table_z_N=w['table_z_N'],
                    pad_pairs=w['pad_pairs'],slider_mm=w['slides'][0]*1000)
            first=next((x for x in g if x['table']),None)
            crossings=[w for w in g if gap(w)<=0]
            touched=[x for x in g if x['table']]
            way=stage.get('support_reference',{})
            result.append(dict(index=i,stage=stage['label'],target=k,start_s=t0,
                closed_t=source['finished_time'],tcp_on_close_mm=contact,
                approach_cos=float(np.dot(plan[:3,2],T[:3,2])),
                requested_gap_mm=support(plan[:3,3])-contact,
                first_table=row(first),first_crossing=row(crossings[0] if crossings else None),
                last_solved=row(g[-1]),min_gap_mm=min(map(gap,g)),
                first_crossing_minus_touch_ms=1000*(crossings[0]['t']-first['t'])
                    if first and crossings else None,
                total=len(g),table=len(touched),predicted=len(crossings),
                above_on_table=sum(gap(w)>0 for w in touched),
                below_without_support=sum(not w['table'] for w in crossings),
                clock_held=way.get('held',{}).get('time_s') if way.get('held') else None,
                pending_reference=way.get('remaining'),solver_peak_table_N=max(v['table_z_N'] for v in g),
                release_followed=any(s['label']=='release' and 'finished_time' in s
                    for s in stages[i+1:i+2])))
            print(path.name[:6],k,'goal %+.3f'%result[-1]['requested_gap_mm'],
                  'touch %+.3f'%gap(first) if first else 'no touch',
                  'end %+.3f'%gap(g[-1]),len(touched),len(crossings),
                  result[-1]['above_on_table'],result[-1]['below_without_support'])
        source=None
    return dict(run=path.name,stage_sha=sha(raw),solver_sha=sha(path/'solve.jsonl.gz'),lower=result)


if __name__=='__main__':
    put(Path(os.environ['R04_OUTPUT'])/'geometry.json',dict(
        note='Same calibrated table. Compare height at end of closing with support transfer. '
             'No inference, no control. Solved contacts and forces only for offline scoring. '
             'Correlated timesteps in a few episodes, not independent rates.',
        normal=axes[:,2].tolist(),runs=[compare(Path(p)) for p in sys.argv[1:]]))
