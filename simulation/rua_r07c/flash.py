"""Render-only, worker side. The actor never reads the fixture schedule."""
import numpy as np


def update(clock,count,state,sim):
    if count==clock.anchor+1:
        from r03e_boxes import SLOTS
        m=sim.model
        ids=np.where(m.geom_bodyid==m.body_name2id(SLOTS[1]))[0]
        geom,=[j for j in ids if m.geom_rgba[j,3]>0]
        clock.saved_material=(geom,m.geom_rgba[geom,:3].copy())
        m.geom_rgba[geom,:3]=[1,.04,.04]
        clock.record('renderer_change_after_sample',count,float(state['time']))
    elif getattr(clock,'saved_material',None) is not None and count%clock.period_steps==0:
        # 'obs' already measured before this callback. The next capture sees restoration.
        geom,base=clock.saved_material
        sim.model.geom_rgba[geom,:3]=base
        clock.saved_material=None
        clock.record('renderer_restore_after_sample',count,float(state['time']))
