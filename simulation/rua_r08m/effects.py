"""Post-run physical evidence only. Never imported by the policy or controller."""
import gzip
import json
from collections import defaultdict
import math
import os
from pathlib import Path
import sys
import numpy as np
from scipy.spatial.transform import Rotation

from model import axes, table, half
from rua_f.loads import channels


def read(p):
    return json.loads(p.read_bytes())


def support(tcp):
    return 1000 * float((np.asarray(tcp) - table) @ axes[:,2] - half[2])


def solve(run):
    # Native implicitfast observer records solved contacts before integration.
    groups = defaultdict(list)
    with gzip.open(run/'solve.jsonl.gz') as f:
        for r in map(json.loads,f):
            assert r['run'] == run.name
            t = r['solve_s']
            g = groups[r['target']]
            assert math.isclose(t, g[-1]['post'] if g else 0., abs_tol=1e-8)
            links = r['contacts']
            top = [c for c in links if c['role'] == 'table']
            pads = {tuple(c['body']) for c in links if c['role'] == 'hand'}
            hand, desk, other, squeeze = channels(r, [0,0,1])
            g.append(dict(t=t, post=r['post_s'], stage=r['stage'], xyz=r['xyz_m'],
                          tcp=r['tcp_m'], slides=r['slides_m'], mass=r['mass_kg'],
                          v_pre=r['z_pre_m_s'], v_post=r['z_post_m_s'],
                          pad_pairs=len(pads), table=len(top), n_other=sum(c['role']=='other' for c in links),
                          min_gap_mm=min((1000*c['gap_m'] for c in top),default=None),
                          hand_z_N=hand, table_z_N=desk, other_z_N=other, hand_normals_N=squeeze,
                          residual_N=r['net_z_residual_N']))
    assert len({len(v) for v in groups.values()}) == 1
    return groups


def brief(g):
    xyz = np.asarray([v['xyz'] for v in g])
    first = g[0]
    pp = [v for v in g if v['pad_pairs']>=2 and not v['table'] and not v['n_other']]
    tail = []
    for v in reversed(g):
        if not v['table'] or v['pad_pairs'] or v['n_other']:
            break
        tail.append(v)
    table_gaps = [v['min_gap_mm'] for v in g if v['table']]
    q = [v for v in g if v['table'] and v['pad_pairs']]
    return dict(solve_count=len(g), first_s=first['t'], last_s=g[-1]['t'],
                xyz_first=first['xyz'], xyz_last=g[-1]['xyz'],
                net_xy_mm=float(np.linalg.norm(xyz[-1,:2]-xyz[0,:2])*1000),
                peak_xyz_shift_mm=float(np.max(np.linalg.norm(xyz-xyz[0],axis=1))*1000),
                peak_rise_mm=float((xyz[:,2].max()-xyz[0,2])*1000),
                both_sides_off_support_s=sum(v['post']-v['t'] for v in pp),
                hand_z_mean_off_support_N=float(np.mean([v['hand_z_N'] for v in pp])) if pp else None,
                first_hand_and_table=q[0] if q else None,
                min_table_gap_mm=min(table_gaps,default=None),
                peak_table_z_N=max(r['table_z_N'] for r in g),
                min_hand_z_N=min(r['hand_z_N'] for r in g),
                max_abs_balance_error_N=max(abs(r['residual_N']) for r in g),
                table_only_tail_s=tail[0]['t']-tail[-1]['t'] if tail else None,
                tail_drift_from_end_mm=1000*max((math.dist(v['xyz'],g[-1]['xyz']) for v in tail),default=0) if tail else None,
                tcp_withdraw_mm=1000*math.dist(tail[0]['tcp'],tail[-1]['tcp']) if tail else None,
                end=g[-1])


def effects(run):
    run=Path(run)
    ops=read(run/'operations.json')
    stages=read(run/'stages.json')
    groups=solve(run)
    markers=[v['actual_before']['sim_time'] for v in ops] or [0]
    windows=[]
    for i,st in enumerate(stages):
        if st['label'] not in ('close','lift','carry','lower','release','withdraw'):
            continue
        lo,hi=st['initial_time'],stages[i+1]['initial_time'] if i+1<len(stages) else math.inf
        label=st['label']
        phase=dict(label=label, start=lo, duration_ms=st.get('duration_ms'))
        if 'nominal_tcp' in st:
            T=np.asarray(st['nominal_tcp'])
            phase.update(nominal_height_mm=support(T[:3,3]),
                         nominal_tilt_deg=math.degrees(math.acos(np.clip(-T[:3,2]@axes[:,2],-1,1))))
        if 'actual_tcp' in st:
            phase['measured_height_mm']=support(np.array(st['actual_tcp'])[:3,3])
        for name, group in groups.items():
            w=[v for v in group if lo-1e-8<=v['t']<hi-1e-8]
            if not w or not any(v['pad_pairs'] for v in w):
                continue
            evidence=brief(w)
            evidence.update(end_height_mm=support(w[-1]['tcp']))
            if label=='lower':
                crossings=[v for v in w if v['table']]
                evidence.update(first_support=crossings[0] if crossings else None,
                    first_support_tcp_mm=support(crossings[0]['tcp']) if crossings else None,
                    last_rows=w[-6:], penetration_guard_times_s=[v['t'] for v in crossings if v['min_gap_mm'] < -1.5])
            phase[name]=evidence
        windows.append(phase)
    end_s=next(iter(groups.values()))[-1]['post']
    keys=[dict(n=op['operation_number'],id=op['attempt_id'],tool=op['tool'],t0=op['actual_before']['sim_time'],
               t1=op['actual_after']['sim_time'],status=op['status'],partial=op['partial'],reason=op.get('reason'),
               halted=op['halted'],stages=op['stages']) for op in ops]
    if ops:
        assert end_s+1e-8>=keys[-1]['t1']
    with np.load(run/'physics.npz',allow_pickle=False) as z:
        last_trace=float(z['time'][-1])
    output=dict(run=run.name, stages=windows, operations=keys,
        all_solve_steps=len(next(iter(groups.values()))), last_integrated_s=end_s,
        last_10ms_sample_s=last_trace, scope='Pre-integration solver evidence. Slides are post-step. No inference of state after end.',
        objects={k:brief([v for v in g if v['t']>=markers[0]-1e-8]) for k,g in groups.items()})
    print(run.name,keys[-1]['status'] if keys else None,end_s,flush=True)
    return output


if __name__=='__main__':
    for arg in sys.argv[1:]:
        out=effects(arg)
        (Path(os.environ['R04_OUTPUT'])/(out['run']+'.json')).write_text(json.dumps(out,allow_nan=False,indent=2))
