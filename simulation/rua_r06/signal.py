"""Local R06 renderer-only experiment. No commands, privileged labels or new forces."""
from rua_r05.clock import SensorClock
from r04_clock import CueClock

PROFILES={('--r06-'+key,):key for key in ('cue','other','late','transfer','aircue','airother','steady','airflash')}
# Diagnostic CLI only. Normal '--signal steady' still uses the one-argument OSC worker.
PROFILES[('--r06-steady','--r08f-s005-joint')]='steady'
PROFILES[('--r06-steady','--r08f-f014-joint')]='steady'
PROFILES[('--r06-steady','--r08f-ora-level')]='steady'
PROFILES[('--r06-steady','--r08f-ora-hold')]='steady'
PROFILES[('--r06-steady','--r08f-ora-level','--r08f-ora-hold')]='steady'
PROFILES[('--r06-steady','--r08f-ora-level','--r08f-ora-hold','--r08f-ora-descent')]='steady'
PROFILES[('--r06-steady','--r08f-ora-level','--r08f-ora-hold','--r08f-full-lower')]='steady'
PROFILES[('--r06-steady','--r08f-ora-level','--r08f-ora-hold','--r08f-full-lower','--r08f-ora-ramp')]='steady'


class SignalClock(SensorClock):
    def __init__(self,out,case):
        super().__init__(out)
        if case not in PROFILES.values():raise ValueError('case')
        self.case=case
        self.anchor=None
        self.changed=False

    def begin_action(self,count,action,*,cmd=None,facts=None):
        if self.case=='steady':return
        if self.case in ('aircue','airother','airflash'):
            # Experimental timing only. Never require the agent to arm a watch.
            if (self.anchor is None and action=='carry' and isinstance(cmd,dict)
                    and set(cmd)-{'watch_pixel'}=={'xyz','quat'}
                    and facts==dict(empty=False,supported=False,opposed_recent=True)):
                self.anchor=count
            return
        trigger='carry' if self.case=='transfer' else 'close'
        if self.anchor is None and action==trigger:
            self.anchor=count

    def after(self,count,obs,state,cu,sim):
        if self.case=='airflash' and self.anchor is not None:
            from rua_r07c.flash import update
            update(self,count,state,sim)
            return super().after(count,obs,state,cu,sim)
        if self.anchor is not None and not self.changed:
            # At least one earlier control sample. Late changes only after the
            # first regularly scheduled image that could show the early change.
            tick=self.anchor+1
            if self.case=='late':tick=(self.anchor//self.period_steps+2)*self.period_steps
            if count==tick:
                CueClock.change(sim,'other' if self.case in ('other','airother') else 'cue')
                self.record('renderer_change_after_sample',count,float(state['time']))
                self.changed=True
        super().after(count,obs,state,cu,sim)
