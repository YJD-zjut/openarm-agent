"""Isolated open-hand descent diagnostics. No object or robot state access.

Midpoint refinement adapted from MoveIt 2 CartesianInterpolator,
validateAndImproveInterval, see upstream/moveit-cartesian-LICENSE.
Use the local full-pose IK, scipy Slerp and a continuous joint spline.
"""
import numpy as np
from scipy.interpolate import CubicSpline
from scipy.spatial.transform import Rotation,Slerp
from plan import mj,fk,Planner
from rua_r08m.free_sweep import default_body


def nodes(start,goal):
    m=default_body()
    p=Planner(m)
    d=mj.MjData(m)

    def pose(q):
        d.qpos[9:16]=q
        mj.mj_kinematics(m,d)
        return fk(d).copy()
    a,b=pose(start),pose(goal)
    slerp=Slerp([0.,1.],Rotation.from_matrix(np.stack([a[:3,:3],b[:3,:3]])))
    points=[(0.,start)]
    errors=[]

    def refine(t0,t1,u,v):
        mid=(t0+t1)*.5
        seed=(u+v)*.5
        wanted=np.eye(4)
        wanted[:3,3]=a[:3,3]*(1-mid)+b[:3,3]*mid
        wanted[:3,:3]=slerp(mid).as_matrix()
        w=pose(seed)
        dist=float(np.linalg.norm(w[:3,3]-wanted[:3,3]))
        angle=float(Rotation.from_matrix(w[:3,:3]@wanted[:3,:3].T).magnitude())
        errors.append([mid,dist,angle])
        if dist<=.001 and angle<=.01:
            points.append((t1,v))
            return
        if t1-t0<1e-5:raise ValueError('cartesian_resolution')
        q=p.ik(wanted,seed)
        if q is None:raise ValueError('cartesian_midpoint_ik')
        refine(t0,mid,u,q)
        refine(mid,t1,q,v)
    refine(0.,1.,start,goal)
    return points,errors


def path(start,goal,n):
    """Bound new joint step speeds and accelerations to the peak of the
    original cubic across the seven identical-time joint trajectories.
    """
    lo,hi=default_body().actuator_ctrlrange[8:15].T
    # Local diagnostic allocation ceiling, same as a full stroke on the
    # widest joint in the installed move(). Not a physical feasibility claim.
    max_samples=int(max(.65,1.9*float(np.max(hi-lo)))*1000)
    ends=np.asarray([start,goal],float)
    if (ends.shape!=(2,7) or not np.isfinite(ends).all()
            or np.any(ends<lo) or np.any(ends>hi) or type(n) is not int
            or not 0<n<=max_samples):
        raise ValueError('invalid endpoints')
    start,goal=ends
    points,errors=nodes(start,goal)
    t,q=zip(*points)
    spline=CubicSpline(t,np.array(q))
    distance=float(np.max(np.abs(start-goal)))
    if not np.isfinite(distance) or distance<=0 or n<=0:raise ValueError('zero path')
    peak=1.5*distance/n
    acceleration=6*distance/(n*n)
    def sample(count):
        x=np.arange(count+1,dtype=float)/count
        z=x*x*(3-2*x)
        y=spline(z)
        y[0]=start
        y[-1]=goal
        steps=float(np.max(abs(np.diff(y,axis=0))))
        jerk2=float(np.max(abs(np.diff(y,n=2,axis=0))))
        return y[1:],steps,jerk2
    count=n
    while True:
        if count>max_samples:raise ValueError('spline_sample_budget')
        out,dq,ddq=sample(count)
        if np.any(out<lo) or np.any(out>hi):raise ValueError('spline_joint_limit')
        if not np.isfinite([dq,ddq]).all():raise ValueError('invalid samples')
        factor=max(dq/peak,np.sqrt(ddq/acceleration))
        if factor<=1+1e-9:break
        count=max(count+1,int(np.ceil(count*factor)))
    return out,dict(source='cartesian_midpoint',baseline_ms=n,reference_ms=count,
        knots=len(t),root_distance_mm=1000*errors[0][1],root_rotation_rad=errors[0][2],
        joint_peak_rad_s=dq*1000,joint_accel_rad_s2=ddq*1e6)
