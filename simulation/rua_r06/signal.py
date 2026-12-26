"""Local R06 renderer-only experiment. No commands, privileged labels or new forces."""
from rua_r05.clock import SensorClock
from r04_clock import CueClock

PROFILES={('--r06-'+key,):key for key in ('cue','other','late','transfer')}


class SignalClock(SensorClock):
    def __init__(self,out,case):
        super().__init__(out)
        if case not in PROFILES.values():raise ValueError('case')
        self.case=case
        self.anchor=None
        self.changed=False

    def begin_action(self,count,action):
        trigger='carry' if self.case=='transfer' else 'close'
        if self.anchor is None and action==trigger:
            self.anchor=count

    def after(self,count,obs,state,cu,sim):
        if self.anchor is not None and not self.changed:
            # At least one earlier control sample. Late changes only after the
            # first regularly scheduled image that could show the early change.
            tick=self.anchor+1
            if self.case=='late':tick=(self.anchor//self.period_steps+2)*self.period_steps
            if count==tick:
                CueClock.change(sim,'other' if self.case=='other' else 'cue')
                self.record('renderer_change_after_sample',count,float(state['time']))
                self.changed=True
        super().after(count,obs,state,cu,sim)
