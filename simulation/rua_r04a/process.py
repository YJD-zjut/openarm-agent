"""Offline only: distinguish geometry, force and action status in recorded fixtures."""
from pathlib import Path
import os,json,gzip
import numpy as np
from model import make,read,mj
from plan import PADS,contact_name
from rua_g2.load_review import evidence
from rua_g2.clearance import archived

def analyze(p):
    cfg=read(p/'config.json')
    ops=read(p/'operations.json')
    rows=[r for r in map(json.loads,gzip.open(p/'solve.jsonl.gz')) if r['target']=='block0']
    assert all(r['run']==p.name for r in rows)
    result=dict(run=p.name,load=evidence(rows),ops=[(o['tool'],o['status'],o.get('reason')) for o in ops],
                post_release_clearance=archived(p))
    if (p/'pose_result.json').exists():
        q=read(p/'pose_result.json')
        result['residual']=[q['residual_m'],q['residual_rad']]
    if (p/'collision.json').exists():
        m=make(cfg);d=mj.MjData(m)
        bad=read(p/'collision.json')
        result['contact_time']=bad[0]
        result['unexpected']=[x for x in bad[1] if 'front_table' not in x]
        hand=[(r['solve_s'],c) for r in rows for c in r['contacts'] if c['role']=='hand']
        result['first_hand']=hand[0] if hand else None
        st=read(p/'stages.json')[-1]
        op=ops[-1]
        q0=np.asarray(op['actual_before']['joint_state']['position'])
        goal=np.asarray(st['q_goal'])
        assert len(q0)==18
        with np.load(p/'physics.npz') as a:
            k=np.argmin(abs(a['time']-st['initial_time']))
            d.qpos[:]=a['qpos'][k]
            result['object_state_time']=a['time'][k]
        d.qpos[:18]=q0
        closest=[]
        active=[]
        steps=1+int(max(abs(goal-q0[9:16]))/.015)
        for q in np.linspace(q0[9:16],goal,steps*20+1):
            d.qpos[9:16]=q
            mj.mj_forward(m,d)
            active.append(any(set(c.geom)=={m.geom(n).id,m.geom('block0').id} for n in PADS for c in d.contact))
            closest.append(min(mj.mj_geomDistance(m,d,m.geom(n).id,m.geom('block0').id,1.,None) for n in PADS))
        result.update(active_grid=sum(active[::20]),active_dense=sum(active),dense_samples=len(active))
        result['min_original_grid_m']=min(closest[::20])
        result['min_dense_grid_m']=min(closest)
        result['tracking_rad']=st['peak_joint_tracking_rad']
    return result

if __name__=='__main__':
    out=Path(os.environ['R04_OUTPUT'])
    for suffix in ['N','E2','L2']:
        j=out.parent/('R04M-RA17'+suffix)
        assert (j/'exit').exists()
        p=Path('runs')/(j/'log').read_text().split()[1]
        result=analyze(p)
        print(suffix,result)
        (out/(suffix+'.json')).write_text(json.dumps(result,indent=2))
