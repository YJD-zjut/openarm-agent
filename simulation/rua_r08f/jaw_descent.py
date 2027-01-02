"""An OpenArm position-source adapter for ORA's existing gripper ramp.

No force/effort, hidden load, second finger, contact, object or task input.
Only active during the lower segment of opt-in, isolated OpenArm placements.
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


# SDK caps lead at 20 percent of one finger's usable span (not both).
LEAD=.2*STROKE


class MeasuredDescent:
    """An actuator reference for one segment. No new goal, writer or guard."""
    _lower_source=None

    def move(self,q,f,label):
        if label!='lower' or not self.ops or self.ops[-1]['tool']!='place_on_support':
            return super().move(q,f,label)
        if self._lower_source is not None or f!=CLOSE:
            raise ValueError('unexpected jaw command during descent')
        count=len(self.stages)
        first=float(self.d.ctrl[15])
        rows=[]
        requested=[] if getattr(self,'record_requested_arm',False) else None
        self._lower_source=(LowerRamp(self.d.qpos[9:17],first,LEAD,self.m.opt.timestep),rows,requested)
        try:
            return super().move(q,f,label)
        finally:
            self._lower_source=None
            # Keep the requested close and actual servo command distinct.
            # Never use evidence from another operation or persist ramp state.
            if rows:
                name=f'lower-drive-{count}.npy'
                self.stages[count]['slide_reference']=dict(source='ora.ramp_source',
                    first_drive_m=first,max_lead_m=LEAD,max_step_m=MAX_M_PER_MS,
                    ticks=len(rows),last_drive_m=rows[-1][-1],trace=name)
                with (self.run/name).open('xb') as fp:
                    np.save(fp,np.asarray(rows,dtype='<f8'),allow_pickle=False)
                if requested is not None:
                    with (self.run/f'lower-arm-{count}.npy').open('xb')as fp:
                        np.save(fp,np.asarray(requested,dtype='<f8'),allow_pickle=False)

    def _integrate(self):
        active=self._lower_source
        if active is None:
            return super()._integrate()
        if self.stages[-1]['label']!='lower':
            raise RuntimeError('unexpected lower scope')
        source,rows,requested=active
        d=self.d
        if requested is not None:
            requested.append(d.ctrl[8:15].copy())
        q=d.qpos[9:17].copy()
        drive=source.step(q)
        rows.append((float(d.time),*q,float(d.ctrl[15]),drive))
        d.ctrl[15]=drive
        return super()._integrate()
