"""F03 diagnostic only. Compare the SAME empty-hand goals with robosuite JOINT_POSITION.

The joint controller runs inside the existing, instrumented worker. The replay
driver is the sole source of references, and the controller sees joint angles,
not scene labels. No autonomous tool, extra actuation or guard bypass.
"""
from pathlib import Path
import json
import numpy as np
from scipy.spatial.transform import Rotation

PROFILE=('--r06-steady','--r08f-s005-joint')
WRIST=('--r06-steady','--r08f-f014-joint')
SOURCES={
    'R08Y':(PROFILE,'44406922289843c38a2b31e32a5bca22',10,263),
    'R08Z':(WRIST,'f94c84772d4a49978b024b23766cd550',1,10),
}


def require(ok,why):
    if not ok:
        raise RuntimeError('joint diagnostic: '+why)


def command(q,target,span):
    """Normalized joint increments. One shared saturation preserves direction."""
    d=np.asarray(target)-np.asarray(q)
    require(d.shape==(7,) and np.isfinite(d).all() and np.isfinite(span) and span>0,'joint input')
    return d/max(span,float(np.abs(d).max()))


def matches(cmd,wp):
    return (set(cmd)=={'xyz','quat'} and
            np.allclose(cmd['xyz'],wp['xyz'],rtol=0,atol=1e-12) and
            (Rotation.from_quat(cmd['quat'])*Rotation.from_quat(wp['quat']).inv()).magnitude()<1e-12)


def prepare(out,env,scope,count,cmd,action,g,pulse,scene='R08Y'):
    """After begin(), only from an ordinary confirmed empty predecessor."""
    profile,parent,first,prefix=SOURCES[scene]
    if scope.op<first:
        return None
    require(scope.key and action=='move' and g==-1 and not pulse and
            not scope.link and not scope.previous and not scope.block and not scope.done and
            scope.track.body is None and scope.track.facts['empty'] is True and
            not scope.track.until_support and not scope.loaded and scope.width==25,'phase')
    plan=json.loads((out/'joint-comparison.json').read_bytes())
    i=scope.op-first
    require(plan['run']==out.name and plan['profile']==list(profile) and
            plan['parent']==parent and
            (i!=0 or (count==prefix and np.array_equal(scope.d.qpos[:7],plan['q0']))) and
            0<=i<len(plan['nodes']),'identity')
    goal=plan['nodes'][i]
    require(matches(cmd,goal) and (i or plan['static']['hit_samples']==0),'pose')
    q=np.array(goal['q'],float)
    m=scope.m
    lo,hi=m.jnt_range[:7].T
    require(q.shape==(7,) and np.all((q>=lo)&(q<=hi)) and
            np.array_equal(m.actuator_trnid[:7,0],np.arange(7)) and
            np.array_equal(m.jnt_qposadr[:7],np.arange(7)) and
            np.array_equal(m.jnt_dofadr[:7],np.arange(7)),'joint order/range')
    return Segment(out,env,scope,i,q)


class Segment:
    def __init__(self,out,env,scope,index,goal):
        from r01_b3 import backend
        from robosuite.utils.buffers import DeltaBuffer
        self.env,self.scope=env,scope
        self.robot=env.robots[0]
        self.index,self.goal=index,goal
        self.log=out/'evaluation'/'joint-control.jsonl'
        d=scope.d
        before=[x.copy() for x in (d.qpos,d.qvel,d.ctrl)]
        t=d.time
        self.ctrl=c=backend(env.sim,'JOINT_POSITION')
        self.buffer=DeltaBuffer(dim=8)
        require(t==d.time and all(np.array_equal(a,b) for a,b in zip(before,(d.qpos,d.qvel,d.ctrl))),
                'controller construction changed physical state')
        require(c.control_dim==7 and c.impedance_mode=='fixed' and np.all(c.input_max==1)
                and np.all(c.input_min==-1) and np.all(c.output_max==c.output_max[0])
                and np.all(c.output_min==-c.output_max) and env.env.action_dim==7 and
                self.robot.action_dim==7,'controller profile')
        self.span=float(c.output_max[0])

    def advance(self,step,g):
        """Use the same step, contacts, samples, torque clipping, clock and trace."""
        r,env,d=self.robot,self.env.env,self.scope.d
        before=d.qpos[:7].copy()
        act=command(before,self.goal,self.span)
        old=r.controller,r.recent_actions,env._action_dim
        try:
            r.controller=self.ctrl
            r.recent_actions=self.buffer
            env._action_dim=r.action_dim
            require(env.action_dim==8 and g==-1,'interface')
            step(np.r_[act,g])
        finally:
            r.controller,r.recent_actions,env._action_dim=old
        row=dict(execution=self.scope.key[0],index=self.index,post_s=float(d.time),
            before=before.tolist(),after=d.qpos[:7].tolist(),goal=self.goal.tolist(),
            input=act.tolist(),range_rad=self.span,setpoint=self.ctrl.goal_qpos.tolist(),
            kp=np.asarray(self.ctrl.kp).tolist(),kd=np.asarray(self.ctrl.kd).tolist(),
            last_torque=r.torques.tolist())
        with self.log.open('a') as h:
            print(json.dumps(row,allow_nan=False),file=h)
