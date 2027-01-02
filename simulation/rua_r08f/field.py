"""Use the original wrist inspection heights to cover multiple possible surfaces."""
import numpy as np
from model import pose,axes


def margins(s,items,T):
    out=[]
    for item in items:
        uv=s.projection(item,T)
        if not np.isfinite(uv).all():
            raise ValueError('nonfinite_projection')
        out.append(float(min(uv.min(),([640,480]-uv).min())))
    return out


def survey(s,items,center,R,u,q,*,all_heights=False,verify_fk=False):
    """Select a view only when it covers every hypothesis and all local legs are clear."""
    choices=[]
    winner=None
    for h in (.081,.066,.055,.045):
        T=pose(center+axes[:,2]*h,R)
        row=dict(rise=h,px=margins(s,items,T))
        choices.append(row)
        if min(row['px'])<9:
            continue
        if verify_fk and h==.081:
            # This is the unchanged approach, already offered separately.
            continue
        v=u if h==.081 else s.planner.ik(T,u)
        if v is None:
            row['reason']='ik'
            continue
        if verify_fk:
            from plan import fk,mj
            d=s.planner.test
            d.qpos[9:16]=v
            mj.mj_kinematics(s.m,d)
            row['fk_px']=margins(s,items,fk(d))
            if min(row['fk_px'])<9.:
                row['reason']='realized_field'
                continue
        if s.planner.check(s.d,[u,v,q,u]):
            row['reason']='local_sweep'
            continue
        row['reason']='clear'
        if winner is None:
            winner=(row,v)
            if not all_heights:
                break
    return winner,choices


def fit(s,items,center,R,u,q,*,all_heights=False):
    """Fit all projected corners by translating along the measured table.

    Optimize in mm. The constrained optimizer only proposes a camera pose.
    Verify projection at the achieved FK, run the original IK and sweeps, and
    retain the old view if there is no trustworthy proposal.
    """
    from scipy.optimize import minimize
    from plan import fk,mj
    choices=[]
    winner=None
    for h in (.081,.066,.055,.045):
        def camera(x):
            return pose(center+axes@np.r_[x*.001,h],R)

        def image(x):
            T=camera(x)
            return np.concatenate([s.projection(item,T) for item in items])

        def inside(x):
            uv=image(x)
            return np.r_[uv.ravel(),([640.,480.]-uv).ravel()]-9.

        row=dict(rise=h)
        choices.append(row)
        try:
            sol=minimize(lambda a:float(a@a),np.zeros(2),jac=lambda a:2*a,
                         constraints=dict(type='ineq',fun=inside),method='SLSQP')
        except (ValueError,FloatingPointError):
            row['reason']='invalid_projection'
            continue
        row['optimizer']=int(sol.status)
        if not sol.success or not np.isfinite(sol.x).all():
            row['reason']='optimizer'
            continue
        T=camera(sol.x)
        row.update(shift_mm=sol.x.tolist(),px=margins(s,items,T))
        if min(row['px'])<9.-1e-5:
            row['reason']='field'
            continue
        v=s.planner.ik(T,u)
        if v is None:
            row['reason']='ik'
            continue
        d=s.planner.test
        d.qpos[9:16]=v
        mj.mj_kinematics(s.m,d)
        row.update(fk_px=margins(s,items,fk(d)))
        if min(row['fk_px'])<9.-1e-5:
            row['reason']='realized_field'
            continue
        if s.planner.check(s.d,[u,v,q,u]):
            row['reason']='local_sweep'
            continue
        row['reason']='clear'
        if winner is None:
            winner=(row,v)
            if not all_heights:
                break
    return winner,choices
