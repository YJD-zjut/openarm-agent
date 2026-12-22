"""Opt-in sensor publication using existing post-control observations only."""
from r02_clock import Clock


class SensorClock(Clock):
    def __init__(self,out,period_steps=5):
        if type(period_steps) is not int or period_steps < 1:
            raise ValueError('positive capture period required')
        super().__init__(out,'D2',capture_step=-1)
        self.period_steps=period_steps

    def begin_command(self, count, sim, execution):
        # No physics elapsed while the serial caller was thinking. Re-anchor
        # on the first actual input, never pass that pause as catch-up credit.
        self.record('pacing_boundary',count,sim,execution=execution)
        self.origin=None

    def packet_name(self,count):
        return f'r05-frame-{count}.npz'

    def after(self,count,obs,state,cu,sim):
        # The existing Clock needs two measured states to derive velocity.
        # Missing initial history is not replaced with a fabricated measurement.
        self.capture_step=count if self.previous is not None and count%self.period_steps==0 else -1
        super().after(count,obs,state,cu,sim)
