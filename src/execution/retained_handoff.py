"""Pure command-continuity checks; never substitute measured position for retained command."""
import numpy as np

POSITION_LSB = 25.0 / 65535


def vector(value):
    a=np.asarray(value,dtype=float)
    if a.shape!=(7,) or not np.isfinite(a).all(): raise ValueError('seven_finite_joints_required')
    return a


def require_continuity(before, after, tolerance=POSITION_LSB):
    error=float(np.max(abs(vector(before)-vector(after))))
    if error>tolerance+1e-12: raise ValueError('retained_command_discontinuity')
    return error


def command_continuous_plan(plan, retained, actual, *, blend_seconds):
    """Build a NEW plan with retained compensation fading via smoothstep.

    Input geometric plan starts at measured actual. Output command path starts at
    retained command and ends at the SAME planned goal. It must be rechecked for
    collisions and dynamics: not an authorization to execute a modified old plan.
    """
    import copy
    retained,actual=vector(retained),vector(actual)
    points=plan['points'];times=np.array([p['time_from_start_s'] for p in points],float)
    if len(points)<2 or not np.isfinite(times).all() or times[0]!=0 or np.any(np.diff(times)<=0):
        raise ValueError('invalid_trajectory_times')
    require_continuity(points[0]['positions'],actual,tolerance=.003)
    if not 0<blend_seconds<=times[-1]: raise ValueError('invalid_blend_duration')
    delta=retained-vector(points[0]['positions']);out=copy.deepcopy(plan)
    for p,t in zip(out['points'],times):
        u=min(1.,t/blend_seconds)
        w=1-10*u**3+15*u**4-6*u**5
        dw=(-30*u**2+60*u**3-30*u**4)/blend_seconds if u<1 else 0.
        ddw=(-60*u+180*u**2-120*u**3)/blend_seconds**2 if u<1 else 0.
        p['positions']=(vector(p['positions'])+w*delta).tolist()
        for key,scale in [('velocities',dw),('accelerations',ddw)]:
            if p.get(key):p[key]=(vector(p[key])+scale*delta).tolist()
    require_continuity(out['points'][0]['positions'],retained,tolerance=1e-10)
    require_continuity(out['points'][-1]['positions'],points[-1]['positions'],tolerance=1e-10)
    out.update(command_continuity={'retained_start':retained.tolist(),'actual_start':actual.tolist(),
        'blend_seconds':blend_seconds,'first_command_max_error_rad':0.,
        'interpolation_requires_open_loop_control':True},
        execution_authorized=False,requires_modified_path_collision_and_dynamics_review=True)
    out.pop('command_path_review',None)
    return out
