"""OpenArm simulation query: body-only dynamics and visible surface hypotheses.

There is no Live/Sim, object state, task, mask owner, guard receipt, score or
dispatcher in this module. Inputs are measured joints, current motor reference,
a planned joint target, synchronized public RGB-D and known installation.
"""
from dataclasses import dataclass
from functools import lru_cache
import time

import numpy as np
from scipy.spatial import ConvexHull, cKDTree
from scipy.spatial.transform import Rotation
from model import make, mj
from plan import fk

PALM='openarm_right_hand_collision'


@lru_cache(maxsize=1)
def default_body():
    # This model has the known robot, cameras, base and table only.
    m=make({'objects':[]})
    if m.nq!=18 or m.nv!=18 or m.nu!=16 or m.opt.timestep!=.001:
        raise ValueError('incompatible isolated body')
    return m


@dataclass(frozen=True)
class Path:
    time: np.ndarray
    reference: np.ndarray
    tracked: np.ndarray
    velocity: np.ndarray


def simulate(qpos, qvel, ctrl, goal):
    """Same commanded angular path and nominal hold as backend.Sim.move.

    The scratch solver is not the live planner or an alternate execution path.
    Never feed back a future measurement. The real body may have external loads.
    """
    m=default_body()
    d=mj.MjData(m)
    d.qpos[:]=np.asarray(qpos)
    d.qvel[:]=np.asarray(qvel)
    d.ctrl[:]=np.asarray(ctrl)
    a=d.ctrl[8:15].copy()
    n=int(max(.65,1.9*np.max(abs(a-goal)))*1000)
    t=np.minimum(np.arange(n+451)/n,1.)
    ref=a+(goal-a)*(t*t*(3-2*t))[:,None]
    if not all(np.isfinite(v).all() for v in (qpos,qvel,ctrl,ref)):
        raise ValueError('nonfinite_body')
    times=[]; tracked=[]; velocities=[]
    for j,v in enumerate(ref):
        if j:
            d.ctrl[8:15]=v
            mj.mj_step(m,d)
        times.append(d.time)
        tracked.append(d.qpos.copy())
        velocities.append(d.qvel.copy())
    return Path(np.asarray(times),ref,np.asarray(tracked),np.asarray(velocities))


@lru_cache(maxsize=1)
def palm():
    m=default_body()
    gid=m.geom(PALM).id
    mesh=m.geom_dataid[gid]
    assert mesh>=0 and m.geom_type[gid]==mj.mjtGeom.mjGEOM_MESH
    n=m.mesh_vertadr[mesh]
    vertices=m.mesh_vert[n:n+m.mesh_vertnum[mesh]].astype(float)
    hull=ConvexHull(vertices)
    return gid,hull.equations,vertices[hull.vertices]


def poses(joints):
    m=default_body()
    d=mj.MjData(m)
    gid,_,_=palm()
    points=[]; rotations=[]; tcp=[]
    for q in joints:
        d.qpos[:]=q
        mj.mj_kinematics(m,d)
        mj.mj_camlight(m,d)
        mj.mj_fwdPosition(m,d)
        points.append(d.geom_xpos[gid].copy())
        rotations.append(d.geom_xmat[gid].reshape(3,3).copy())
        tcp.append(fk(d).copy())
    return np.array(points),np.array(rotations),np.array(tcp)


def foreign_points(obs,q,path_xyz):
    """Discard rays intercepted by the known movable robot in either model.

    Conservative silhouette exclusion can also hide an object in front of
    the arm. No use of per-instance labels, collision ownership or truth.
    """
    m=default_body()
    d=mj.MjData(m)
    d.qpos[:]=q
    mj.mj_forward(m,d)
    loc=obs.view.xyz
    valid=obs.view.valid & np.isfinite(loc).all(axis=2)
    gid,_,_=palm()
    r=float(m.geom_rbound[gid])
    roi=valid & np.all((loc>=path_xyz.min(axis=0)-r)&(loc<=path_xyz.max(axis=0)+r),axis=2)
    y,x=np.nonzero(roi)
    pts=loc[y,x]
    centre=np.ascontiguousarray(obs.view.source['T_base_camera'],dtype=float)[:3,3].copy()
    rays=pts-centre
    g=np.empty(len(pts),np.int32)
    dist=np.empty(len(pts))
    if len(pts):
        rays/=np.linalg.norm(rays,axis=1)[:,None]
        mj.mj_multiRay(m,d,centre,rays.ravel(),None,0,-1,g,dist,None,len(pts),np.inf)
    keep=g<0
    return pts[keep],np.c_[x,y][keep],dict(finite=int(valid.sum()),in_bounds=len(pts),
                                            silhouette_excluded=int((~keep).sum()))


def closest(path, t, pts, pixels):
    """Worst half-space margin among points within a palm bounding sphere.

    Positive margin is a lower bound on distance, NOT clearance. A negative
    value places a measured sample inside the simulated convex palm hull.
    This measurement is not a guaranteed collision, even if negative.
    """
    xyz,mat,tcp=path
    gid,planes,vertices=palm()
    m=default_body()
    r=float(m.geom_rbound[gid])
    assert np.linalg.norm(vertices,axis=1).max()<=r+1e-7
    if not len(pts):
        return None
    tree=cKDTree(pts)
    best=np.inf
    answer=None
    for i,p in enumerate(xyz):
        ids=tree.query_ball_point(p,r)
        if not ids:
            continue
        local=(pts[ids]-p)@mat[i]
        # Cull by local bounding box only when it proves the point cannot
        # lower the best half-space value. Always keep interior candidates.
        values=np.full(len(ids),-np.inf)
        for j in range(0,len(planes),16):
            subset=np.flatnonzero(values<best)
            if not len(subset):
                break
            a=planes[j:j+16]
            score=np.einsum('ij,kj->ik',local[subset],a[:,:3])+a[:,3]
            values[subset]=np.maximum(values[subset],score.max(axis=1))
        k=int(np.argmin(values))
        if values[k]<best:
            best=float(values[k])
            match=ids[k]
            answer=dict(at_offset_s=float(t[i]),plane_margin_m=best,pixel=pixels[match].tolist(),
                        base_m=pts[match].tolist())
    return answer


def inspect_path(path, observations):
    p=path.tracked
    nominal=p.copy()
    nominal[:,9:16]=path.reference
    a=poses(nominal)
    b=poses(p)
    data=[]
    for obs in observations:
        points,pixels,counts=foreign_points(obs,p[0],np.vstack((a[0],b[0])))
        data.append(dict(camera=obs.identity.camera,snapshot=obs.identity.snapshot_id,
                         capture_s=obs.identity.time_s,counts=counts,
                         reference=closest(a,path.time,points,pixels),
                         free_response=closest(b,path.time,points,pixels)))
    err=np.linalg.norm(a[2][:,:3,3]-b[2][:,:3,3],axis=1)
    ang=Rotation.from_matrix(a[2][:,:3,:3]@b[2][:,:3,:3].transpose(0,2,1)).magnitude()
    return dict(surface=data,body_steps=len(path.time)-1,
                peak_paired_tcp_delta_m=float(err.max()),peak_paired_tcp_rotation_rad=float(ang.max()),
                tcp_approach_base=a[2][-1,:3,2].tolist(), palm_at_goal_base_m=a[0][-1].tolist(),
                peak_joint_tracking_rad=float(np.abs(p[:,9:16]-path.reference).max()),
                evidence='body-only simulation, no movable objects, against each visible depth separately; '
                    'minimum convex palm plane margin within its bounding sphere. Negative means visible sample inside model. '
                    'Self silhouettes excluded. Missing, positive or negative alone does not prove free path or contact. '
                    'Prediction only. Other links, occluded areas, world motion, payload and slip outside this test.',
                executed=False,dispatch_authorization=None)


def predict(qpos,qvel,ctrl,goal,observations):
    begin=time.monotonic_ns()
    path=simulate(qpos,qvel,ctrl,goal)
    out=inspect_path(path,observations)
    out['cost_s']=(time.monotonic_ns()-begin)*1e-9
    return out
