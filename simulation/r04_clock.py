"""Isolated visual intervention. Only renderer material changes, never dynamics."""
from r02_clock import Clock
import numpy as np


class CueClock(Clock):
    def __init__(self, out, condition):
        super().__init__(out, 'D2', capture_step=75)
        from r04b_watchdog import FLAGS
        self.dynamic=condition in FLAGS
        self.start=None
        self.completed=None
        if not self.dynamic and condition not in ('same','cue','other'):
            raise ValueError('condition')
        self.condition=condition

    def after(self,count,obs,state,cu,sim):
        # The renderer has already sampled this step. Changes start on the next step.
        kind=self.condition
        change=count==16 and kind in ('cue','other')
        if self.dynamic:
            if kind=='late':
                change=False
            else:
                change=kind!='stable' and self.start is not None and count==self.start+1
            kind='other' if kind=='distractor' else 'cue'
        if change:
            self.record('renderer_change_after_sample',count,float(state['time']))
            self.change(sim,kind)
        self.capture_step=count if count in (15,20,44,59,71,75,81) else -1
        if self.dynamic and self.start is not None and (self.completed is None or count==self.completed+1):
            self.capture_step=count
        super().after(count,obs,state,cu,sim)

    def packet_name(self,count):
        return 'tap.npz' if count==75 else f'frame-{count}.npz'

    @staticmethod
    def change(sim,kind):
        from r03e_boxes import SLOTS
        body=SLOTS[1 if kind=='cue' else 0]
        m=sim.model
        ids=np.where(m.geom_bodyid==m.body_name2id(body))[0]
        visible,=[j for j in ids if m.geom_rgba[j,3]>0]
        m.geom_rgba[visible,:3]=[1,.04,.04] if kind=='cue' else [.04,1,.04]
