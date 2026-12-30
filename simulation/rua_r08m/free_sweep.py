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
    # Broad phase with actual hull planes in six well-separated directions.
    # Reordering has no effect on the final maximum or hull.
    a=hull.equations
    early=np.unique(np.argmax(a[:,:3]@np.vstack((np.eye(3),-np.eye(3))).T,axis=0))
    order=np.r_[early,np.delete(np.arange(len(a)),early)]
    return gid,a[order],vertices[hull.vertices]


def poses(joints):
    m=default_body()
    d=mj.MjData(m)
    gid,_,_=palm()
    points=[]; rotations=[]; tcp=[]
    for q in joints:
        d.qpos[:]=q
        mj.mj_fwdPosition(m,d)
        points.append(d.geom_xpos[gid].copy())
        rotations.append(d.geom_xmat[gid].reshape(3,3).copy())
        tcp.append(fk(d).copy())
    return np.array(points),np.array(rotations),np.array(tcp)


def foreign_points(obs,q,path_xyz):
    """Render a robot-only silhouette using measured joints at exposure.

    Exclude every pixel occupied by this projection. A closer object in
    front of a projected link will also be excluded, so report that loss.
    Only the installation model is rendered. No object geometry or live
    renderer, segmentation, labels or state of the task is available.
    """
    m=default_body()
    d=mj.MjData(m)
    d.qpos[:]=q
    mj.mj_forward(m,d)
    cam=obs.identity.camera
    expected=d.camera(cam)
    T=np.asarray(obs.view.source['T_base_camera'])
    if not (np.allclose(expected.xpos,T[:3,3],atol=1e-8,rtol=0) and
            np.allclose(expected.xmat.reshape(3,3)@np.diag([1,-1,-1]),T[:3,:3],atol=1e-8,rtol=0)):
        raise ValueError('exposure_transform')
    loc=obs.view.xyz
    valid=obs.view.valid & np.isfinite(loc).all(axis=2)
    gid,_,_=palm()
    r=float(m.geom_rbound[gid])
    roi=valid & np.all((loc>=path_xyz.min(axis=0)-r)&(loc<=path_xyz.max(axis=0)+r),axis=2)
    with mj.Renderer(m,height=valid.shape[0],width=valid.shape[1]) as renderer:
        renderer.enable_segmentation_rendering()
        renderer.update_scene(d,camera=cam)
        mask=renderer.render()
    ids,kind=mask[:,:,0],mask[:,:,1]
    robot=(kind==int(mj.mjtObj.mjOBJ_GEOM)) & (ids>=0) & (m.geom_bodyid[ids.clip(0)]!=0)
    y,x=np.nonzero(roi & ~robot)
    return loc[y,x],np.c_[x,y],dict(finite=int(valid.sum()),in_bounds=int(roi.sum()),
                                    silhouette_excluded=int((roi&robot).sum()))


def reference_search(path, t, pts, pixels):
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
    # Vectorized branch-and-bound. Chunks bound temporary memory only.
    for begin in range(0,len(xyz),16):
        frame_ids=np.arange(begin,min(begin+16,len(xyz)))
        found=tree.query_ball_point(xyz[frame_ids],r,return_sorted=True)
        lens=np.fromiter(map(len,found),dtype=int)
        if not lens.sum():
            continue
        rows=np.repeat(frame_ids,lens)
        ids=np.concatenate(found).astype(int)
        local=np.einsum('ij,ijk->ik',pts[ids]-xyz[rows],mat[rows])
        # Compute an upper bound using an actual candidate. Any omitted
        # point must already have a larger maximum on a subset of planes.
        for first,last in [(0,6),(6,38),(38,len(planes))]:
            face=planes[first:last]
            trial=np.empty(len(local))
            for j in range(0,len(local),2048):
                margin=np.einsum('ij,kj->ik',local[j:j+2048],face[:,:3])+face[:,3]
                trial[j:j+2048]=margin.max(axis=1)
            if first:
                trial=np.maximum(trial,prior)
            k=int(np.argmin(trial))
            if trial[k]>=best:
                break
            actual=float((planes[:,:3]@local[k]+planes[:,3]).max())
            if actual<best:
                best=actual
                match=ids[k]
                answer=dict(at_offset_s=float(t[rows[k]]),plane_margin_m=best,
                            pixel=pixels[match].tolist(),base_m=pts[match].tolist())
            keep=trial<best
            if not keep.any():
                break
            rows,ids,local,prior=rows[keep],ids[keep],local[keep],trial[keep]
    return answer


def closest(path, t, pts, pixels):
    """Same exact objective as reference_search, share bounds over time blocks.

    At times j where a point p is within radius r of c_j, the distance to
    face (n,b) is bounded below by p.u - max_j c_j.u + b -
    r max_j ||R_j n - u|| for any unit vector u. Thus a point pruned by
    even one plane cannot improve the incumbent anywhere in that block.
    """
    if not len(pts):
        return None
    xyz,rot,_=path
    gid,planes,_=palm()
    radius=float(default_body().geom_rbound[gid])
    best=np.inf
    answer=None
    # Local exact refinement on retained samples; blocks are a batching
    # choice only, never a sampling stride, maximum duration or risk cutoff.
    def visit(begin,end,ids):
        nonlocal best,answer
        if np.isfinite(best):
            face=planes[:6]
            mid=(begin+end)//2
            u=face[:,:3]@rot[mid].T
            c=xyz[begin:end]
            motion=np.einsum('ijk,pk->ipj',rot[begin:end],face[:,:3])
            cost=(c@u.T+radius*np.linalg.norm(motion-u[None,:,:],axis=-1)).max(axis=0)
            score=pts[ids]@u.T + face[:,3]-cost
            ids=ids[(score<=np.nextafter(best,np.inf)+1e-13).all(axis=1)]
        if len(ids)==0:
            return
        if end-begin>8 and (end-begin)*len(ids)>4096:
            m=(begin+end)//2
            visit(begin,m,ids)
            visit(m,end,ids)
            return
        for i in range(begin,end):
            delta=pts[ids]-xyz[i]
            mask=np.einsum('ij,ij->i',delta,delta)<=radius**2
            local=delta[mask]@rot[i]
            remain=ids[mask]
            if len(remain)==0:
                continue
            val=np.full(len(remain),-np.inf)
            for j,k in ((0,6),(6,32),(32,len(planes))):
                face=planes[j:k]
                trial=np.empty(len(local))
                for first in range(0,len(local),1024):
                    m=np.einsum('ij,kj->ik',local[first:first+1024],face[:,:3])+face[:,3]
                    trial[first:first+1024]=m.max(axis=1)
                val=np.maximum(val,trial)
                idx=int(np.argmin(val))
                if val[idx]>=best:
                    break
                margin=float((planes[:,:3]@local[idx]+planes[:,3]).max())
                if margin<best:
                    best=margin
                    which=remain[idx]
                    answer=dict(at_offset_s=float(t[i]),plane_margin_m=margin,
                                pixel=pixels[which].tolist(),base_m=pts[which].tolist())
                keep=val<best
                if not keep.any():
                    break
                val,local,remain=val[keep],local[keep],remain[keep]
    # End is often closest on approach and start on retreat. Establish a
    # good feasible bound, then certify against *every* trajectory sample.
    ids=np.arange(len(pts))
    for a in (0,len(t)-1,len(t)//2):
        visit(a,a+1,ids)
    visit(0,len(t),ids)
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
