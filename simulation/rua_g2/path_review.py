"""No integration. Compare historical samples with command interpolation and measured motion."""
import gzip,json,sys
from pathlib import Path
import numpy as np
import mujoco as mj
from model import make,read
from plan import collisions
from rua_g2.clearance import box_bound


def review(p):
    model=make(read(p/'config.json'))
    stages=read(p/'stages.json')
    stage=stages[1]
    raw=np.load(p/'physics.npz')
    t=raw['time']
    start=stage['initial_time']
    q=raw['qpos']
    d=mj.MjData(model)
    target=model.geom('block0')
    h=model.geom('openarm_right_left_finger_collision')
    mesh=h.dataid[0]
    j=model.mesh_vertadr[mesh]
    v=model.mesh_vert[j:j+model.mesh_vertnum[mesh]]
    def check(state):
        d.qpos[:]=state
        mj.mj_fwdPosition(model,d)
        R=d.geom_xmat.reshape(-1,3,3)
        w=v@R[h.id].T+d.geom_xpos[h.id]
        separation=box_bound((w-d.geom_xpos[target.id])@R[target.id],target.size)
        return separation,bool(collisions(model,d))
    # Use exact start joints from snapshot. Remainder is a measured near-start surrogate.
    packets=[read(f) for f in p.glob('*.body.json')]
    m,=[x['measurement'] for x in packets if abs(x['measurement']['time_s']-start)<1e-7]
    assert m['state_id']==read(p/'operations.json')[1]['observation_before']
    idx=int(np.argmin(abs(t-start)))
    seed=q[idx].copy()
    seed[:18]=np.array(read(p/'operations.json')[1]['actual_before']['joint_state']['position'])
    goal=stage['q_goal']
    def sample(u):
        a=seed.copy()
        a[9:16]=u
        return check(a)
    print(p.name,'start',start,'surrogate other state dt',t[idx]-start)
    for name,seq in [('planner',np.linspace(seed[9:16],goal,2+int(np.max(abs(seed[9:16]-goal))/.015))),
                     ('dense',np.linspace(seed[9:16],goal,int(stage['duration_ms'])+1)),
                     ('recorded_control',raw['ctrl'][t>start,8:15])]:
        g,c=zip(*(sample(u) for u in seq))
        print(name,len(g),'min bound mm',min(g)*1000,'collision samples',sum(c))
    print('tracking max rad',stage['peak_joint_tracking_rad'])
    if (p/'collision.json').exists():
        print('stop',read(p/'collision.json')[0],read(p/'collision.json')[1][-1])
        with gzip.open(p/'solve.jsonl.gz') as f:
            row=[r for r in map(json.loads,f) if r['target']=='block0'][-1]
        print('pre',row['solve_s'],'hand',[(c['gap_m'],c['force_N']) for c in row['contacts'] if c['role']=='hand'])


if __name__=='__main__':
    for folder in sys.argv[1:]:
        review(Path(folder))
