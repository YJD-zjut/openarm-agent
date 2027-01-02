"""Delay individual axes of a checked Ruckig descent, isolated simulation.

The input is a servo model and a nominal reference. No contact or payload
state is used to choose a path, change timing, or authorize a release.
"""
from hashlib import sha256
import numpy as np
from rua_r08m.foundation.retime import produce
from .axis_timing import time_constants,references
from .jaw_descent import CLOSE


def offset_path(m,p,meta,mode):
    if (mode not in ('wait','half','full') or meta['source']!='ruckig'
            or np.shape(p)!=(meta['reference_ms'],) or p[0]<=0
            or p[-1]!=1 or not np.all(np.diff(p)>0)):
        raise ValueError('invalid lower timing')
    tau=time_constants(m)
    diff=np.rint((tau.max()-tau)/m.opt.timestep).astype(int)
    extra=int(diff.max())
    # Equal time in all arms of the comparison. Slower joints lead.
    # They then hold their own final command while the others finish.
    delays=(np.full_like(diff,extra) if mode=='wait' else diff if mode=='full'
            else extra-(extra-diff)//2)
    u=np.arange(1,len(p)+extra+1)[:,None]-delays[None,:]
    coeff=np.r_[0.,p][np.clip(u,0,len(p))]
    return coeff,dict(meta,source='offset_ruckig',descent=mode,extra_ms=extra,
                      reference_ms=len(coeff),offset_ms=delays.tolist())


class LowerTiming:
    lower_timing=None

    def segment_progress(self,label,n):
        result=super().segment_progress(label,n)
        if label!='lower' or self.lower_timing is None:return result
        p,meta=result
        return offset_path(self.m,p,meta,self.lower_timing)


def validate(s,n,a,b,coeff,metadata):
    # The original Sim.move sweep has run. Also check all candidate knots on
    # a scratch body, including the actual -> retained command transition.
    if (s.locked or not s.ops or s.ops[-1]['tool']!='place_on_support' or
            a.shape!=(8,) or b.shape!=(8,) or a[-1]!=CLOSE or b[-1]!=CLOSE or
            not np.array_equal(s.d.ctrl[8:],a)):
        raise ValueError('invalid lower origin')
    expected,ref=offset_path(s.m,*produce(n),s.lower_timing)
    if metadata!=ref or not np.array_equal(coeff,expected):
        raise ValueError('changed lower timing')
    q=references(a[:7],b[:7],coeff)
    u=np.column_stack((q,np.full(len(q),CLOSE)))
    bounds=s.m.actuator_ctrlrange[8:]
    if (not np.array_equal(u[-1],b) or not np.isfinite(u).all() or
            not (u>=bounds[:,0]).all() or not (u<=bounds[:,1]).all()):
        raise ValueError('lower reference limit')
    path=np.vstack((s.d.qpos[9:16],a[:7],q))
    if s.planner.check(s.d,path):
        raise ValueError('lower_command_collision')
    return u,dict(ref,additional_sweep_nodes=len(path),
                  arm_reference_sha256=sha256(q.astype('<f8').tobytes()).hexdigest())
