"""Sealed offline comparison of the two pairs and original traces, through withdrawal."""
import io,json
from pathlib import Path
import numpy as np
from model import make
from plan import PADS, contact_name, mj
from .episode_check import check
from .gap_audit import records,face_bound
from .openarm_audit import digest


def evaluate(t):
    path=Path(__file__).parent/('F'+t)
    r=json.loads((path/'report.json').read_bytes())
    root=Path('runs')/r['run']
    hashes={k:v for v,k in (q.split('  ',1) for q in (path/'originals.sha256').read_text().splitlines())}
    for name in ('config.json','physics.npz','stages.json','operations.json'):
        check(digest(root/name)==hashes[str(root/name)],name)
    j=Path('runs/r08-jobs')/r['job']
    check(digest(j/'effects.json')==hashes[str(j/'effects.json')] and
          all(v==r[k] for k,v in json.loads((j/'effects.json').read_bytes()).items()),'report')
    _,_,get=records(r['source_tag'])
    check(get('config.json')==(root/'config.json').read_bytes(),'configuration')
    m=make(json.loads(get('config.json')))
    s=mj.MjData(m)
    target,=[i for i in range(m.ngeom) if contact_name(m,i)=='block0']
    pads=[i for i in range(m.ngeom) if contact_name(m,i) in PADS]
    v=r['vertical']
    other=r['physical']['block1']
    b=r['physical']['block0']
    cmp=r['comparison']
    check(all(cmp['prefix_exact'].values()) and cmp['same_s'] and cmp['same_goal'] and cmp['same_start'],'prefix')
    with np.load(root/'physics.npz') as p,np.load(io.BytesIO(get('physics.npz'))) as q:
        t0=v['initial_time']
        through=len(p['time'])
        eq=all(np.array_equal(p[k],q[k][:through]) for k in ('time','qpos','qvel','ctrl'))
        ts=p['time']
        rows=np.flatnonzero((ts>=t0-1e-9)&(ts<=t0+.001*v['duration_ms']+1e-9))
        gaps=[]
        for i in rows:
            s.qpos[:]=p['qpos'][i]
            mj.mj_forward(m,s)
            gaps.append(face_bound(m,s,pads,target))
        i=int(np.argmin(gaps))
        return dict(tag=t,run=r['run'],base=r['source_tag'],solver_stop=r['reason'],compared=through,
              subseries_equal_to_original=eq,up_ms=v['duration_ms'],peak_error_rad=v['peak_joint_tracking_rad'],
              axis_separation_lower_bound_mm=gaps[i],nearest_axis_s=float(ts[rows[i]]),
              net_xy_mm=b['net_xy_mm'], other_shift_mm=other['net_xy_mm'],
              hand_steps=b['pad_contact_steps_from_vertical'],table_tail_s=b['table_only_tail_s'],
              withdraw_mm=b['tcp_withdraw_mm'],drift_mm=b['tail_drift_from_end_mm'],
              cost_s=r['elapsed_s'],sim_s=r['sim_s'],physical_prefix_rows=cmp['prefix'])


if __name__=='__main__':
    print(json.dumps([evaluate(t) for t in ('105','106','107','108','112','113')],indent=1,allow_nan=False))
