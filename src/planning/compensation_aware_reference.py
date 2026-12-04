"""Offline bounded same-goal reference; no controller or hardware I/O."""
import time
import numpy as np
from scipy.optimize import least_squares
from scipy.spatial.transform import Rotation


def bounded_reference(model, actual, retained, goal, *, motion_seconds=8., reserve_rad=np.deg2rad(2)):
    actual=np.asarray(actual,float);retained=np.asarray(retained,float);goal=np.asarray(goal,float)
    if actual.shape!=(7,) or retained.shape!=(7,) or goal.shape!=(4,4) or not np.isfinite(np.r_[actual,retained,goal.ravel()]).all():
        raise ValueError('invalid_bounded_reference_input')
    if motion_seconds<=0 or reserve_rad<0:raise ValueError('invalid_bounded_reference_settings')
    if not model.within_limits(actual) or not model.within_limits(retained):raise ValueError('anchor_outside_joint_bounds')
    seed=retained-actual
    lower=np.maximum(model.lower_bounds,model.lower_bounds-seed+reserve_rad)
    upper=np.minimum(model.upper_bounds,model.upper_bounds-seed-reserve_rad)
    if np.any(lower>=upper):raise ValueError('no_compensated_joint_headroom')
    def error(q):
        t=model.forward(q)
        return np.r_[t[:3,3]-goal[:3,3],.08*Rotation.from_matrix(goal[:3,:3].T@t[:3,:3]).as_rotvec()]
    # Original actual-state seed first. Additional deterministic posture seeds
    # change only numerical initialization, never the commanded starting state.
    starts=[('actual',actual)]
    for joint in (1,3):
        for direction in (-1,1):
            start=actual.copy();start[joint]+=direction*.3
            starts.append((f'joint{joint+1}_{direction:+d}',start))
    attempts=[];seen=set()
    for label,start in starts:
        start=np.clip(start,lower+1e-10,upper-1e-10)
        identity=tuple(start)
        if identity in seen:continue
        seen.add(identity);began=time.monotonic()
        fit=least_squares(error,start,bounds=(lower,upper),
                          xtol=1e-12,ftol=1e-12,gtol=1e-12,max_nfev=800)
        residual=error(fit.x);pos=float(np.linalg.norm(residual[:3]));angle=float(np.linalg.norm(residual[3:])/.08)
        accepted=bool(pos<=.0001 and angle<=np.deg2rad(.1))
        attempts.append({'initialization':label,'evaluations':fit.nfev,
            'position_residual_mm':pos*1000,'orientation_residual_deg':float(np.rad2deg(angle)),
            'accepted':accepted,'elapsed_seconds':time.monotonic()-began})
        if accepted:break
    else:
        failure=ValueError('compensated_goal_not_reachable')
        failure.solver_attempts=attempts  # Diagnostic detail, not proof of global infeasibility.
        raise failure
    times=np.arange(0,8+motion_seconds+.010,.02)
    u=np.clip((times-2)/motion_seconds,0,1);blend=u**3*(10+u*(-15+6*u))
    q=actual+blend[:,None]*(fit.x-actual);command=q+seed
    if np.any(command<model.lower_bounds) or np.any(command>model.upper_bounds):raise ValueError('bounded_reference_command_outside_limits')
    evidence={'method':'compensation_aware_bounded_endpoint_and_quintic_joint_reference',
              'endpoint_position_residual_mm':pos*1000,'endpoint_orientation_residual_deg':float(np.rad2deg(angle)),
              'solver_attempts':attempts,'solver_search_exhaustive':False,
              'planning_reserve_deg':float(np.rad2deg(reserve_rad)),
              'seed_rad':seed.tolist(),'endpoint_nominal_rad':fit.x.tolist(),
              'endpoint_seeded_command_rad':command[-1].tolist(),
              'path_shape':'joint_interpolation_not_straight_cartesian; collision review required',
              'execution_authorized':False}
    return np.c_[times,q],evidence
