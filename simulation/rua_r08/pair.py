"""Check the response of the two robosuite OSC variants at the same observed states.
Offline only: fixed records, measured velocities, no stepping. Neutral nullspace reference
set to the measured current q for each comparison, no private historical state inferred.
"""
from pathlib import Path
import sys,json,numpy as np
from r01_b3 import Static,MjSim,backend

def compare(p):
    k=Static(p/'actual.xml')
    sim=MjSim(k.m)
    rows=[]
    with (p/'evaluation/trace.jsonl').open() as f:
        trace=[json.loads(next(f)) for _ in range(317)]
    for t in range(263,317):
        z=np.array(trace[t-1]['state'][1:])
        assert len(z)==k.m.nq+k.m.nv
        sim.data.qpos[:]=z[:k.m.nq]
        sim.data.qvel[:]=z[k.m.nq:]
        sim.forward()
        ctrl=backend(sim,'OSC_POSE')
        assert ctrl.uncoupling
        ctrl.set_goal(np.array(trace[t]['u'][:6]))
        J=ctrl.J_full
        M=ctrl.mass_matrix
        rec=dict(at=t,q4=z[3],q4_speed=sim.data.qvel[3])
        for mode in ('split','full'):
            ctrl.uncoupling=mode=='split'
            tau=ctrl.run_controller()
            clipped=ctrl.clip_torques(tau)
            acc=np.linalg.solve(M,clipped-ctrl.torque_compensation)
            rec[mode]=dict(q4_free_accel=acc[3],clipping_Nm=float(np.max(abs(tau-clipped))),
                           max_abs_Nm=float(max(abs(tau))),linear=(J[:3]@acc).tolist())
        rows.append(rec)
    return rows
if __name__=='__main__':print(json.dumps(compare(Path(sys.argv[1])),indent=2,allow_nan=False))
