"""OpenArm query only. No action ID, contact lease, gripper command or dispatch."""
import numpy as np
import mujoco as mj
from scipy.optimize import least_squares
from planning.grasp_frames import tool_rotation, contact_offset, unit
from plan import Planner, fk
from model import pose, axes


def vector(x):
    x=np.asarray(x,float)
    if x.shape!=(3,) or not np.isfinite(x).all():
        raise ValueError('expected finite 3-vector')
    return x


def patch_width(patch, closing):
    """Projected extent of visible top rectangle only. No hidden-depth inference."""
    w=np.asarray(patch['span'],float)
    y=float(patch['yaw'])
    if w.shape!=(2,) or min(w)<=0 or not np.isfinite([*w,y]).all():
        raise ValueError('invalid patch')
    R=np.array([[np.cos(y),-np.sin(y)],[np.sin(y),np.cos(y)]])
    return float(abs(unit(closing,'closing') @ axes[:,:2] @ R) @ w)


def inspect(model, measured_qpos, config, center, closing=None, approach=None, *, with_solution=False):
    """Position, position + directed closure, or full pose, all in base metres."""
    center=vector(center)
    offset, provenance=contact_offset(config)
    if offset is None:
        raise ValueError('unknown contact center')
    d=mj.MjData(model)
    qpos=np.asarray(measured_qpos,float)
    if qpos.shape!=d.qpos.shape or not np.isfinite(qpos).all():
        raise ValueError('invalid snapshot')
    d.qpos[:]=qpos
    initial=qpos[9:16].copy()
    planner=Planner(model)
    mode='position'
    if closing is not None:
        closing=unit(closing,'closing')
        mode='directed_closing'
    if approach is not None:
        if closing is None or abs(unit(approach,'approach')@closing)>1e-6:
            raise ValueError('need perpendicular axes')
        R=tool_rotation(approach,closing,[0,0,1],[0,1,0])
        q=planner.ik(pose(center-R@offset,R),initial)
        mode='full'
    else:
        # V233 B / constraint_supplement residual. No implicit downward direction.
        def residual(q):
            planner.test.qpos[9:16]=q
            mj.mj_kinematics(model,planner.test)
            T=fk(planner.test)
            p=T[:3,3]+T[:3,:3]@offset-center
            return p if closing is None else np.r_[p,.08*(T[:3,1]-closing)]
        lo,hi=model.jnt_range[9:16].T
        fit=least_squares(residual,np.clip(initial,lo,hi),bounds=(lo,hi))
        q=fit.x if (np.linalg.norm(fit.fun[:3])<=.0001 and
                    np.linalg.norm(fit.fun[3:])<=.08*.0011) else None
    out=dict(mode=mode, offset=provenance, dispatchable=False, load_checked=False,
             requested_center_m=center.tolist(), solution_found=q is not None)
    if q is not None:
        bad=planner.check(d,[initial,q])
        planner.test.qpos[9:16]=q
        mj.mj_kinematics(model,planner.test)
        t=fk(planner.test)
        out.update(sampled_conflicts=bad, achieved_tcp=t.tolist(),
                   error_m=float(np.linalg.norm(t[:3,3]+t[:3,:3]@offset-center)),
                   closing_error=None if closing is None else float(np.linalg.norm(t[:3,1]-closing)))
    return (out,q) if with_solution else out


def box_query(patch, current_tcp, *, config, mode='auto'):
    """Conditional on a box hypothesis. Never shrink declared width to the visible region."""
    from planning.grasp_frames import grasp_candidates
    if patch['edge']:
        raise ValueError('incomplete rectangle')
    top=vector(patch['top'])
    x,y=patch['span']
    yaw=patch['yaw']
    up=axes[:,2]
    u=axes[:,:2]@np.array([np.cos(yaw),np.sin(yaw)])
    v=np.cross(up,u)
    patch_width(patch,u)
    surface=dict(top_center_base_m=top,normal_base=up,major_axis_base=u,
                 length_m=x,width_m=y,footprint_base_m=np.array(
                     [top+i*x*u/2+j*y*v/2 for i in (-1,1) for j in (-1,1)]))
    rows,source=grasp_candidates(surface,dict(config,approach_axis_tcp=[0,0,1],
                                  closing_axis_tcp=[0,1,0]),current_tcp,mode)
    for row in rows:
        row.update(execution_authorized=False, shape_assumption='box, visible top only')
    return rows,source
