"""Static MuJoCo distance queries on archived states only. No step, command or planner mutation."""
from pathlib import Path
import json
import sys
import numpy as np
from model import make, mj
from plan import PADS


def read(p):
    return json.loads(p.read_bytes())


def diagnose(folder, target):
    stages=read(folder/'stages.json')
    release,withdraw=stages[-2:]
    assert (release['label'],withdraw['label'])==('release','withdraw')
    start=withdraw['initial_time']
    assert release['finished_time']==start
    with np.load(folder/'physics.npz') as f:
        t,q,u=f['time'],f['qpos'],f['ctrl']
    left=int(np.searchsorted(t,start))-1
    right=left+1
    m=make(read(folder/'config.json'))
    d=mj.MjData(m)
    addr=read(folder/'layout.json')[target]
    box=m.geom(target).id
    fingers={m.geom(name).id:name for name in sorted(PADS)}
    vertices={}
    for g in fingers:
        mesh=m.geom_dataid[g]
        start_vert=m.mesh_vertadr[mesh]
        vertices[g]=m.mesh_vert[start_vert:start_vert+m.mesh_vertnum[mesh]].astype(float)
    def gap(state):
        d.qpos[:]=state
        mj.mj_forward(m,d)
        center=d.geom_xpos[box]
        axes=d.geom_xmat[box].reshape(3,3)
        gaps=[]
        for g,name in fingers.items():
            # A positive interval gap proves separation. Nonpositive alone is inconclusive.
            v=vertices[g] @ d.geom_xmat[g].reshape(3,3).T
            projected=(v+d.geom_xpos[g]-center) @ axes
            sep=np.maximum(projected.min(0),-projected.max(0))-m.geom_size[box]
            hit=any(set(c.geom)=={box,g} for c in d.contact)
            gaps.append((float(1000*sep.max()),name,hit))
        best=min(gaps)
        return best[0],best[1],any(row[2] for row in gaps)
    def sweep(anchor):
        s=q[anchor].copy()
        a,b=s[9:16].copy(),np.array(withdraw['q_goal'])
        def run(n):
            values=[]
            for alpha in np.linspace(0.,1.,n):
                s[9:16]=(1-alpha)*a+alpha*b
                values.append((*gap(s),float(alpha)))
            return dict(samples=n,minimum=min(values),hits=sum(v[2] for v in values))
        return dict(delta_ms=1000*(t[anchor]-start),
                    discrete=run(2+int(np.max(abs(a-b))/.015)),dense=run(1001))
    indices=np.flatnonzero((t>=start)&(t<=start+withdraw['duration_ms']/1000))
    def measured(arm_ctrl=False,freeze_obj=False):
        values=[]
        for k in indices:
            s=q[k].copy()
            if arm_ctrl:
                s[9:16]=u[k,8:15]
            if freeze_obj:
                s[addr:addr+7]=q[left,addr:addr+7]
            values.append((*gap(s),float(1000*(t[k]-start))))
        return dict(minimum=min(values),hits=sum(v[2] for v in values),last=values[-1])
    r=dict(run=folder.name,target=target,start=start,
           last_trace_elapsed_ms=1000*(t[-1]-start),brackets=[sweep(left),sweep(right)],
           actual=measured(),frozen_object=measured(freeze_obj=True),
           commanded_arm=measured(arm_ctrl=True),commanded_arm_frozen_object=measured(True,True))
    if (folder/'collision.json').exists():
        time,pairs=read(folder/'collision.json')
        r.update(stop_ms=(time-start)*1000,stop_pairs=pairs)
    if (folder/'window.json').exists():
        end=read(folder/'window.json')['T1']
        if end['locked']:
            r['post_step_locked']=gap(end['qpos'])
    return r

if __name__=='__main__':
    base=Path(sys.argv[1])/'runs'
    trials={'A04':('d9cddaff','block0'),'F07':('c08ea01f','block0'),'F06':('8ce02592','block1')}
    out={}
    for name,(prefix,target) in trials.items():
        folder,=base.glob(prefix+'*')
        out[name]=diagnose(folder,target)
    print(json.dumps(out,indent=2))
