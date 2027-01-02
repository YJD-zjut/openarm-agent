"""Per-solve Panda position adapter for the pinned ORA GripperRampSource.

A profile of the same robosuite writer. Only measured joint positions and
the last actuator target reach this servo. No simulator contacts, estimated
force, target object, task, direct state writes or extra simulation steps.
"""
from types import SimpleNamespace as NS
import numpy as np
from .upstream.ora.ramp_source import GripperRampSource,PHYSICS_STEP_S,SDK_GRIPPER_LEAD_M


class PositionRamp:
    def __init__(self,rate_per_s,lead):
        self.rate=rate_per_s
        self.lead=lead
        self.sign=None
        self.source=None

    def apply(self,sign,q,previous,index):
        if (q.shape!=(9,) or previous.shape!=(2,) or not np.isfinite(q).all()
                or not np.isfinite(previous).all() or abs(previous.sum())>1e-10
                or not -.00000001<=previous[0]<=.04000001 or sign not in (-1,0,1)):
            raise ValueError('unexpected jaw command or measurement')
        if sign==0:
            self.sign=0
            return previous.copy(),False
        measured={'panda':dict(gripper_finger_qpos=q[7:],arm_joint_qpos=q[:7])}
        if sign!=self.sign:
            plant=NS(gripper_name='jaw',gripper_scale=(0.,.04),
                     gripper_move=dict(sign=1,mimic=(0.,-1.,0.)))
            mgr=NS(process_name=str,control_manager=NS(prev_control=[dict(jaw=dict(position=previous))]))
            session=NS(robots=dict(panda=plant),environment=NS(robot_manager=mgr))
            targets={'panda':dict(opening='close' if sign>0 else 'open',
                max_lead_m=self.lead,rate_per_s=self.rate,
                # The optional hold lead and its 10-step switch are disabled.
                hold_lead_m=None,end=dict(stall_still_step=0.))}
            self.source=GripperRampSource(session,targets,measured)
            self.sign=sign
        else:
            if abs(self.source.commanded['panda']-previous[0])>1e-10:
                raise ValueError('changed drive outside ramp')
            self.source.observe((index-1)%25,measured)
        x=np.asarray(self.source.request(index)['jaw']['position'])
        if (x.shape!=(2,) or not np.isfinite(x).all() or abs(x.sum())>1e-10
                or not 0.<=x[0]<=.04 or np.max(abs(x-previous))>.00020000001):
            raise ValueError('invalid jaw rate or range')
        return x,self.source.lead_limited['panda']


class JawDrive:
    """Activate on first explicit close. Preserve the calibrated reset."""
    def __init__(self,robot,*,lead=SDK_GRIPPER_LEAD_M):
        m=robot.sim.model
        hand=robot.gripper
        channels=[m.actuator_name2id(k) for k in hand.actuators]
        bounds=m.actuator_ctrlrange[channels]
        if (type(hand).__name__!='PandaGripper' or hand.dof!=1 or hand.speed!=.01
                or 'format_action' in vars(hand) or channels!=[7,8]
                or list(robot._ref_gripper_joint_pos_indexes)!=[7,8]
                or not np.array_equal(bounds,[[0.,.04],[-.04,0.]])
                or m.opt.timestep!=PHYSICS_STEP_S or not 0<lead<=SDK_GRIPPER_LEAD_M):
            raise ValueError('unsupported Panda position drive')
        self.rate=hand.speed/(2.*PHYSICS_STEP_S)
        self.bias=bounds.mean(axis=1)
        self.scale=np.diff(bounds,axis=1).ravel()*.5
        self.hand=hand
        self.data=robot.sim.data
        self.ramp=PositionRamp(self.rate,lead)
        self.samples=[]

    def format_action(self,a):
        # Manipulator.grip_action calls this once per solve, and retains
        # ownership of normalization to ctrl ranges and the write itself.
        d=self.data
        prev=d.ctrl[7:9].copy()
        if np.shape(a)!=(1,) or len(self.samples)>=25:
            raise ValueError('invalid actuator interval')
        if not np.allclose(prev,self.bias+self.scale*self.hand.current_action,rtol=0.,atol=1e-10):
            raise ValueError('stale gripper target')
        q=d.qpos[:9].copy()
        goal,limited=self.ramp.apply(float(a[0]),q,prev,len(self.samples))
        self.samples.append((goal[0],limited,abs(goal[0]-q[7]),abs(goal[1]-q[8])))
        self.hand.current_action=(goal-self.bias)/self.scale
        return self.hand.current_action

    def advance(self,action,advance):
        if self.ramp.sign is None and action[-1]!=1:
            return advance(action),None
        if 'format_action' in vars(self.hand):
            raise ValueError('conflicting drive')
        self.samples=[]
        self.hand.format_action=self.format_action
        try:
            result=advance(action)
        finally:
            del self.hand.format_action
        if len(self.samples)!=25:
            raise ValueError('incomplete per-solve jaw interval')
        values=np.asarray(self.samples)
        return result,dict(samples=len(self.samples),limited=int(values[:,1].sum()),
             end_target_m=float(values[-1,0]),max_offset_m=values[:,2:].max(axis=0).tolist(),
             rate_per_s=self.rate,lead_m=self.ramp.lead)
