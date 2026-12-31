"""Table-to-table geometric reference, only for independent simulation comparisons.

Use measured FK at the end of closing as a reference at the same support.
This cannot attest that anything was actually on the support or in the hand.
No object pose, contacts, load, simulation attachment or force in this estimate.
Native guards still own all collision, load, release and withdrawal decisions.
"""
import numpy as np
from model import table, axes, half
from plan import fk
from rua_r05m.simple_framework import SimpleBody


def offset(T):
    """Vertical displacement, not a distance along the normal of a tilted desk."""
    normal=axes[:,2]
    if not (T.shape==(4,4) and np.isfinite(T).all() and normal[2]>0):
        raise ValueError('invalid closing transform or support')
    return float(((T[:3,3]-table)@normal-half[2])/normal[2])


class Plane(SimpleBody):
    # No ContactClock. No use of the native contact flags for advancing references.
    # Same choice of high wrist and approach family as transport08.routes.
    def move(self,q,f,label):
        if label in ('close','open','release'):
            self.lower_tcp_above_table=None
        result=super().move(q,f,label)
        if label=='close':
            measured=fk(self.d).copy()
            h=offset(measured)
            top=getattr(self,'grasp_height',None)
            # Only the envelope already supported by transport08 and Sim.place.
            # Unmodelled grasp geometry retains the original body behaviour.
            valid=(np.dot(measured[:3,2],axes[:,2])<=-.999 and
                   top is not None and 0<h<=top)
            if valid:
                self.lower_tcp_above_table=h
            self.stages[-1]['plane_reference']=dict(source='encoder FK, calibrated table',
                at_s=float(self.d.time),same_table_hypothesis=True,estimated_offset_m=h,
                slide_m=float(self.d.qpos[16]),applied=bool(valid),observed_height_m=top)
        return result
