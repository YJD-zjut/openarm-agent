"""R08 isolated zero-step controller actuation audit. No dispatch."""
import sys,json
from pathlib import Path
import numpy as np
from r01_b3 import MjSim, evaluate, Static
from rua_r08.bridge import audit

def test(p):
    r=audit(p)
    assert r['straight_joint']['hit_samples']==0
    k=Static(p/'actual.xml')
    with (p/'evaluation/trace.jsonl').open() as f:
        trace=[json.loads(next(f)) for _ in range(263)]
    state=trace[-1]['state'][1:k.m.nq+1]
    k.reset(state)
    sim=MjSim(k.m)
    sim.data.qpos[:]=state
    assert np.array_equal(k.m.actuator_trnid[:7,0],np.arange(7))
    q=np.array(r['q0']);target=np.array(r['q'])
    rows=[]
    for n in (1,5,int(np.ceil(max(abs(target-q))/.05))):
        path=np.linspace(q,target,n+1)
        for kind in ['JOINT_POSITION','OSC_POSE']:
            x=[evaluate(sim,k,a,b,kind) for a,b in zip(path,path[1:])]
            rows.append(dict(n=n,kind=kind,peak_abs_action=np.abs([v['action'] for v in x]).max(),
                max_setpoint_error=np.max([v['gap'] for v in x],axis=0).tolist(),
                torque_exceeds=sum(v['exceeds'] for v in x)))
    return dict(source=p.name,rows=rows,scope='Each segment starts exactly at planned q and zero velocity. Joint error rad, OSC mm/rad. Not measured tracking.')
if __name__=='__main__':print(json.dumps(test(Path(sys.argv[1])),indent=2))
