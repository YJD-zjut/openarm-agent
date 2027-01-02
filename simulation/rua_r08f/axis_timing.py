"""Isolated, non-production OpenArm reference comparison. No target or contact query.

For a position servo, neglecting inertia and external forces, a slow ramp
tracks with a lag roughly (kv + b) / kp. This is a low-frequency heuristic,
not an identification of the plant. It cannot replace geometric or dynamic
checks. In particular the reference *between* the ends changes by design.
"""
import numpy as np
import mujoco as mj


def time_constants(m):
    a=slice(8,15)
    joints=m.actuator_trnid[a,0]
    dofs=m.jnt_dofadr[joints]
    kp=m.actuator_gainprm[a,0]
    bias=m.actuator_biasprm[a,:3]
    if not (m.opt.timestep==.001 and
            np.array_equal(dofs,np.arange(9,16)) and
            np.array_equal(m.jnt_qposadr[joints],dofs) and
            np.all(m.actuator_trntype[a]==mj.mjtTrn.mjTRN_JOINT) and
            np.all(m.actuator_dyntype[a]==mj.mjtDyn.mjDYN_NONE) and
            np.all(m.actuator_gaintype[a]==mj.mjtGain.mjGAIN_FIXED) and
            np.all(m.actuator_biastype[a]==mj.mjtBias.mjBIAS_AFFINE) and
            np.all(m.actuator_gear[a,0]==1) and
            np.all(kp>0) and np.all(bias[:,0]==0) and
            np.array_equal(bias[:,1],-kp)):
        raise ValueError('expected right-arm joint position servos')
    seconds=(m.dof_damping[dofs]-bias[:,2])/kp
    if not (np.isfinite(seconds).all() and (seconds>=0).all()):
        raise ValueError('invalid damping response')
    return seconds


def profile(m,n,mode):
    """Rows are 1..N, excluding the old command; time comparisons have equal N."""
    if type(n) is not int or n<=0 or mode not in ('original','uniform','matched','balanced'):
        raise ValueError('reference')
    tau=time_constants(m)
    lag=np.rint((tau.max()-tau)/m.opt.timestep).astype(int)
    ticks=n+(int(lag.max()) if mode!='original' else 0)
    delays=lag if mode=='matched' else np.zeros_like(lag)
    grid=np.arange(1,ticks+1)
    if mode=='balanced':
        delays=lag//2
    x=(grid[:,None]-delays)/(ticks-delays.max())
    x=x.clip(0.,1.)
    coeff=x*x*(3-2*x)
    return coeff,dict(source=mode,baseline_ms=n,reference_ms=ticks,
                      approximate_lag_ms=(1000*tau).tolist(),offset_ms=delays.tolist())


def references(start,goal,coeff):
    a=np.asarray(start)
    b=np.asarray(goal)
    if (a.shape!=(7,) or b.shape!=(7,) or coeff.ndim!=2 or coeff.shape[1]!=7
            or len(coeff)==0 or (np.diff(coeff,axis=0)<0).any() or
            (coeff<0).any() or not (coeff[-1]==1).all()):
        raise ValueError('reference shape or range')
    commands=a+(b-a)*coeff
    commands[-1]=b
    if not np.isfinite(commands).all():
        raise ValueError('invalid position')
    return commands


class CoordinatedExit:
    """R08-F opt-in only. All other segments keep the installed timing."""
    axis_withdrawal=True
    timing_mode='matched'

    def segment_progress(self,label,n):
        if label!='withdraw_vertical':
            return super().segment_progress(label,n)
        return profile(self.m,n,self.timing_mode)


def swept_commands(s,label,n,a,b,coeff,metadata):
    """Second sweep on scratch data, including the measured-to-command gap.

    Retain the independently checked original path. Never use these collision
    results for selecting a grasp, target, reorientation or replacement motion.
    """
    from hashlib import sha256
    if label=='lower' and getattr(s,'lower_timing',None) is not None:
        from .lower_timing import validate
        return validate(s,n,a,b,coeff,metadata)
    if (label!='withdraw_vertical' or s.locked or s.planner.allowed is not None
            or s.planner.payload is not None or s.timing_mode not in ('uniform','matched','balanced')
            or a.shape!=(8,) or b.shape!=(8,) or a[7]!=b[7] or a[7]!=s.m.actuator_ctrlrange[15,1]
            or not np.array_equal(s.d.ctrl[8:],a)):
        raise ValueError('withdrawal_state')
    expected,ref=profile(s.m,n,s.timing_mode)
    if not np.array_equal(coeff,expected) or metadata!=ref:
        raise ValueError('withdrawal_profile')
    q=references(a[:7],b[:7],coeff)
    cmd=np.column_stack((q,np.full(len(q),a[7])))
    bounds=s.m.actuator_ctrlrange[8:]
    if not (np.isfinite(cmd).all() and np.array_equal(cmd[-1],b) and
            (cmd>=bounds[:,0]).all() and (cmd<=bounds[:,1]).all()):
        raise ValueError('withdrawal_limit')
    path=np.vstack((s.d.qpos[9:16],a[:7],q))
    if s.planner.check(s.d,path):
        raise ValueError('withdrawal_command_collision')
    return cmd,dict(metadata,additional_sweep_nodes=len(path),
                    command_sha256=sha256(cmd.astype('<f8').tobytes()).hexdigest())
