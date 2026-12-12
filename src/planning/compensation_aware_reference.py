"""Offline bounded same-goal reference; no controller or hardware I/O."""
import time
import numpy as np
from scipy.optimize import least_squares
from scipy.spatial.transform import Rotation


MOVEIT_ANGLE_RAD = .0011


def bounded_reference(model, actual, retained, goal, *, motion_seconds=8., reserve_rad=np.deg2rad(2),start_hold=2.,end_hold=6.,endpoint_hint=None,deadline=None,moveit_endpoint=False):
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
        if deadline is not None and time.monotonic()>=deadline:
            raise TimeoutError('search_budget_exhausted')
        t=model.forward(q)
        return np.r_[t[:3,3]-goal[:3,3],.08*Rotation.from_matrix(goal[:3,:3].T@t[:3,:3]).as_rotvec()]
    # Original actual-state seed first. Additional deterministic posture seeds
    # change only numerical initialization, never the commanded starting state.
    starts=[('actual',actual)]
    if endpoint_hint is not None:
        hint=np.asarray(endpoint_hint,float)
        if hint.shape==(7,) and np.isfinite(hint).all():starts.insert(0,('prepared_endpoint',hint))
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
        if label=='prepared_endpoint' and np.linalg.norm(error(start)[:3])<=.0001 and np.linalg.norm(error(start)[3:])<=.08*np.deg2rad(.1):
            from types import SimpleNamespace
            fit=SimpleNamespace(x=start,nfev=0)
        else:
            fit=least_squares(error,start,bounds=(lower,upper),
                              xtol=1e-12,ftol=1e-12,gtol=1e-12,max_nfev=800)
        residual=error(fit.x);pos=float(np.linalg.norm(residual[:3]));angle=float(np.linalg.norm(residual[3:])/.08)
        accepted=bool(pos<=.0001 and angle<=np.deg2rad(.1))
        # Only polish a geometric solution that MoveIt would reject. Keep
        # the original candidate on non-convergence for independent rejection.
        refinement = {}
        if moveit_endpoint and accepted and angle > MOVEIT_ANGLE_RAD:
            polished = least_squares(error, fit.x, bounds=(lower, upper), method='dogbox',
                                     xtol=1e-12, ftol=1e-12, gtol=1e-12, max_nfev=20)
            delta = error(polished.x)
            distance = float(np.linalg.norm(delta[:3]))
            rotation = float(np.linalg.norm(delta[3:]) / .08)
            use = distance <= .0001 and rotation <= MOVEIT_ANGLE_RAD
            refinement = {'before_mm': pos * 1000, 'before_rad': angle,
                          'candidate_mm': distance * 1000, 'candidate_rad': rotation,
                          'evaluations': polished.nfev, 'used': use}
            if use:
                fit.x, pos, angle = polished.x, distance, rotation
        attempts.append({'initialization':label,'evaluations':fit.nfev + refinement.get('evaluations', 0),
            **({'refinement': refinement} if refinement else {}),
            'position_residual_mm':pos*1000,'orientation_residual_deg':float(np.rad2deg(angle)),
            'accepted':accepted,'elapsed_seconds':time.monotonic()-began})
        if accepted:break
    else:
        failure=ValueError('compensated_goal_not_reachable')
        failure.solver_attempts=attempts  # Diagnostic detail, not proof of global infeasibility.
        raise failure
    times=np.arange(0,start_hold+end_hold+motion_seconds+.010,.02)
    u=np.clip((times-start_hold)/motion_seconds,0,1);blend=u**3*(10+u*(-15+6*u))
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


def reference_peaks(model, reference):
    """Reference dynamics only; runtime tracking/speed guards are unchanged."""
    t=reference[:,0];q=reference[:,1:]
    v=np.gradient(q,t,axis=0);a=np.gradient(v,t,axis=0)
    poses=np.asarray([model.forward(row) for row in q])
    dt=np.diff(t)
    linear=np.linalg.norm(np.diff(poses[:,:3,3],axis=0),axis=1)/dt
    angular=Rotation.from_matrix(np.swapaxes(poses[:-1,:3,:3],1,2)@poses[1:,:3,:3]).magnitude()/dt
    return {'joint_velocity_rad_s':float(np.abs(v).max()),'joint_acceleration_rad_s2':float(np.abs(a).max()),
            'linear_velocity_m_s':float(linear.max()),'angular_velocity_rad_s':float(angular.max())}


def retime_outbound(model, reference, motion_seconds, envelope):
    """Time-scale the existing geometric path, never shorten by truncation.

    Production input starts with a zero-velocity quintic at t=0. Six seconds
    remain a maximum settling allowance; the existing controller ends earlier
    only after the terminal stable-state condition passes.
    """
    reference=np.asarray(reference,float)
    movement=reference[reference[:,0]<=motion_seconds+1e-9]
    if len(movement)<3 or not np.isfinite(reference).all():raise ValueError('invalid_retiming_reference')
    limits=(envelope['joint_reference_speed_rad_s'],envelope['joint_reference_acceleration_rad_s2'],
            envelope['cartesian_reference_speed_m_s'],envelope['angular_reference_speed_rad_s'])
    if not np.isfinite(limits).all() or min(limits)<=0:raise ValueError('invalid_timing_envelope')
    before=reference_peaks(model,movement)
    def scale(p):return max(p['joint_velocity_rad_s']/limits[0],np.sqrt(p['joint_acceleration_rad_s2']/limits[1]),
                           p['linear_velocity_m_s']/limits[2],p['angular_velocity_rad_s']/limits[3])
    duration=max(.04,np.ceil(motion_seconds*scale(before)/.02)*.02)
    # Interpolation can slightly change discrete acceleration. Stretch rather
    # than waive a failed reference check; no new motion or IK retry occurs.
    for _ in range(4):
        t=np.arange(0,duration+6.+.01,.02);u=np.clip(t/duration,0,1)
        q=np.column_stack([np.interp(u,movement[:,0]/motion_seconds,movement[:,j]) for j in range(1,8)])
        result=np.c_[t,q]
        after=reference_peaks(model,result);ratio=scale(after)
        if ratio<=1.+1e-10:break
        duration=np.ceil(duration*ratio/.02)*.02
    else:raise ValueError('reference_time_parameterization_failed')
    if np.any(q<model.lower_bounds) or np.any(q>model.upper_bounds):raise ValueError('retimed_reference_joint_bounds')
    if not np.allclose(q[0],movement[0,1:],atol=1e-12) or not np.allclose(q[-1],movement[-1,1:],atol=1e-12):
        raise ValueError('retiming_changed_endpoint')
    return result,{'original_motion_seconds':motion_seconds,'motion_seconds':float(duration),
        'maximum_settle_seconds':6.,'start_hold_seconds':0.,'before':before,'after':after,
        'envelope':envelope,'samples':len(result),'path_translation_m':float(np.linalg.norm(model.forward(q[-1])[:3,3]-model.forward(q[0])[:3,3])),
        'path_rotation_rad':float(Rotation.from_matrix(model.forward(q[0])[:3,:3].T@model.forward(q[-1])[:3,:3]).magnitude())}
