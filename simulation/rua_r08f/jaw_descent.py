"""An OpenArm position-source adapter for ORA's existing gripper ramp.

No force/effort, hidden load, second finger, contact, object or task input.
Exercised on isolated low waypoints only.
"""
from types import SimpleNamespace as NS
from math import isfinite
import numpy as np
from .upstream.ora.ramp_source import GripperRampSource,PHYSICS_STEP_S,SDK_GRIPPER_LEAD_M

CLOSE=.012
OPEN=.044
STROKE=OPEN-CLOSE
# Peak slope of the existing 650 ms minimum full-stroke cubic.
MAX_M_PER_MS=1.5*STROKE/650


def measured(q):
    if (q.shape!=(8,) or not np.isfinite(q).all() or not 0<=q[7]<=OPEN):
        raise ValueError('unavailable physical finger measurement')
    return {'right':dict(gripper_finger_qpos=[float(q[7])],arm_joint_qpos=q[:7].copy())}


class LowerRamp:
    def __init__(self,q,drive,lead,dt):
        if (dt!=.001 or not isfinite(lead) or not 0<lead<=SDK_GRIPPER_LEAD_M or
                not CLOSE<=drive<=OPEN):
            raise ValueError('invalid gripper ramp')
        # Do not change the vendored step shared with Panda. Re-express the
        # step cap of this 1 ms actuator in the source's rate units.
        plant=NS(gripper_name='jaw',gripper_scale=(CLOSE,OPEN),
                 gripper_move=dict(sign=1,mimic=(0.,1.,0.)))
        manager=NS(process_name=str,control_manager=NS(prev_control=[dict(jaw=dict(position=[drive]))]))
        session=NS(robots=dict(right=plant),environment=NS(robot_manager=manager))
        targets=dict(right=dict(opening='close',rate_per_s=MAX_M_PER_MS/(STROKE*PHYSICS_STEP_S),
                             max_lead_m=lead,hold_lead_m=None,end=dict(stall_still_step=0.)))
        self.source=GripperRampSource(session,targets,measured(q))
        self.previous=drive
        self.i=0

    def step(self,q):
        self.source.observe(self.i,measured(q))
        u=float(self.source.request(self.i)['jaw']['position'][0])
        if (not CLOSE<=u<=OPEN or abs(u-self.previous)>MAX_M_PER_MS+1.e-12):
            raise RuntimeError('inconsistent gripper motion')
        self.previous=u
        self.i=(self.i+1)%10
        return u
