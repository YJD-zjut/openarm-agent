"""Environment only. No planner, agent, feedback, state setting or privileged observation.

The original schedule uses absolute time. The separate carry fixture uses
an onset relative to a named stage, independent of the requested XY. A lateral force on a free body lasts a
fixed number of physics ticks. Contacts and subsequent flight or sliding are
resolved by the original integrator.
"""
import json
from time import monotonic_ns
import numpy as np

START_MS=1100
SCHEDULE={'quiet':(0,0),'push35':(0,35),'push65':(0,65),'push100':(0,100),'neighbor':(1,35)}


def lateral(s,index,at,record,integrate):
    if s.m.opt.timestep!=.001 or abs(s.d.time*1000-at)>1e-6:
        raise RuntimeError('unexpected environment clock')
    bid=s.m.body('object'+str(index)).id
    force=s.d.xfrc_applied[bid]
    if np.any(force):
        raise RuntimeError('external force conflict')
    force[0]=1.
    try:
        with (s.run/record).open('a') as f:
            print(json.dumps(dict(host_ns=monotonic_ns(),run=s.run.name,
                body=index,t_ms=at,base_N_Nm=force.tolist())),file=f)
        return integrate()
    finally:
        force[0]=0.


def body(base,condition):
    return scheduled(base,*SCHEDULE[condition])


def scheduled(base,index,ticks):
    class Disturbed(base):
        def _integrate(self):
            at=round(self.d.time*1000)
            active=START_MS<=at<START_MS+ticks
            if not active:
                return super()._integrate()
            return lateral(self,index,at,'environment.jsonl',super()._integrate)
    return Disturbed


def during_transfer(base,ticks):
    """Simulation disturbance only. No actuator command, state setting or callback to perception."""
    class Crossing(base):
        first_carry_ms=None

        def _integrate(self):
            at=round(self.d.time*1000)
            if self.first_carry_ms is None and self.stages and self.stages[-1]['label']=='carry':
                self.first_carry_ms=at
            if self.first_carry_ms is None or at>=self.first_carry_ms+ticks:
                return super()._integrate()
            return lateral(self,1,at,'crossing.jsonl',super()._integrate)

    return Crossing
