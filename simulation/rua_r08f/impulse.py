"""Environment only. No planner, agent, feedback, state setting or privileged observation.

The schedule is independent of actions. A lateral force on a free body lasts a
fixed number of physics ticks. Contacts and subsequent flight or sliding are
resolved by the original integrator.
"""
import json
from time import monotonic_ns
import numpy as np

START_MS=1100
SCHEDULE={'quiet':(0,0),'push35':(0,35),'push65':(0,65),'push100':(0,100),'neighbor':(1,35)}


def body(base,condition):
    index,ticks=SCHEDULE[condition]
    class Disturbed(base):
        def _integrate(self):
            at=round(self.d.time*1000)
            active=START_MS<=at<START_MS+ticks
            if not active:
                return super()._integrate()
            if self.m.opt.timestep!=.001 or abs(self.d.time*1000-at)>1e-6:
                raise RuntimeError('unexpected environment clock')
            bid=self.m.body('object'+str(index)).id
            force=self.d.xfrc_applied[bid]
            if np.any(force):
                raise RuntimeError('external force conflict')
            force[0]=1.
            try:
                with (self.run/'environment.jsonl').open('a') as f:
                    print(json.dumps(dict(host_ns=monotonic_ns(),run=self.run.name,
                        body=index,t_ms=at,base_N_Nm=force.tolist())),file=f)
                return super()._integrate()
            finally:
                force[0]=0.
    return Disturbed
