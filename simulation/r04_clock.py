"""Isolated visual intervention. Only renderer material changes, never dynamics."""
from r02_clock import Clock
import numpy as np


class CueClock(Clock):
    def __init__(self, out, condition):
        super().__init__(out, 'D2', capture_step=75)
        if condition not in ('same','cue','other'):
            raise ValueError('condition')
        self.condition=condition

    def after(self,count,obs,state,cu,sim):
        # The renderer has already sampled this step. Changes start on the next step.
        if count==16 and self.condition!='same':
            from r03e_boxes import SLOTS
            body=SLOTS[1 if self.condition=='cue' else 0]
            m=sim.model
            ids=np.where(m.geom_bodyid==m.body_name2id(body))[0]
            visible,=[j for j in ids if m.geom_rgba[j,3]>0]
            m.geom_rgba[visible,:3]=[1,.04,.04] if self.condition=='cue' else [.04,1,.04]
        self.capture_step=count if count in (15,20,44,59,71,75,81) else -1
        super().after(count,obs,state,cu,sim)

    def packet_name(self,count):
        return 'tap.npz' if count==75 else f'frame-{count}.npz'
