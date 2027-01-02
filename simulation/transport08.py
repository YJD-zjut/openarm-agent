"""Bounded yaw relaxation for placement with unconstrained in-plane orientation."""
import numpy as np
from scipy.spatial.transform import Rotation
from plan import pose, Planner, mj


def _blocked(planner, step, bad):
    """Report the original sweep's first rejection only on opt-in trials."""
    if bad and getattr(planner, 'explain_sweep', False):
        def label(value):
            if not isinstance(value, str) or value.startswith("block"):
                return 'scene_geometry'
            return value
        a, b, distance = bad[0]
        step['first_predicted_pair'] = [label(a), label(b), float(distance)]
    return bad


def routes(m, start, R, xy, z, seed, planner, log, height=.05, hybrid=False, *, lower_tcp_above_table=None):
    """Same waypoint heights, joint bounds and IK tolerances as place()."""
    for deg in [0, 10, -10, 20, -20, 30, -30, 45, -45]:
        rot = Rotation.from_euler("z", deg, degrees=True).as_matrix() @ R
        step = dict(yaw_delta_deg=deg)
        log.append(step)
        u = planner.ik(pose([*xy, z + height + .071], rot), seed)
        if u is None:
            step["result"] = "transport_ik"
            continue
        if lower_tcp_above_table is None:
            low_z = z + height - .01055  # frozen legacy path, including evaluation controls
        else:
            if not np.isfinite(lower_tcp_above_table) or not 0 < lower_tcp_above_table <= height:
                raise ValueError("invalid_support_geometry")
            low_z = z + lower_tcp_above_table
            step["lower_tcp_above_table_m"] = lower_tcp_above_table
        q = planner.ik(pose([*xy, low_z], rot), u)
        if q is None:
            step["result"] = "support_ik"
            continue
        if check_pick_place(m,start,seed,u,q,planner,step,hybrid=hybrid):
            return u, q
    return None


def check_pick_place(m,start,seed,u,q,planner,step,*,hybrid=False):
    """Shared original transport, loaded lower and unloaded withdrawal sweeps."""
    proxy = Planner(m)
    proxy.clearance = getattr(planner,"clearance",None)
    proxy.allowed, proxy.payload = planner.allowed, planner.payload
    if hybrid:
        from motion10 import connect
        route = connect(proxy, start, seed.copy(), u, seconds=2)
        step["carry"] = route
        if not route["path"]:
            step["result"] = "carry_blocked"
            return False
    elif _blocked(planner, step, proxy.check(start, [seed, u])):
        step["result"] = "carry_blocked"
        return False
    proxy.support = True
    if _blocked(planner, step, proxy.check(start, [u, q])):
        step["result"] = "lower_blocked"
        return False
    after = mj.MjData(m)
    after.qpos[:] = proxy.test.qpos
    after.qpos[16:18] = 0.044
    proxy.allowed = proxy.payload = None
    if _blocked(planner, step, proxy.check(after, [q, u])):
        step["result"] = "withdraw_blocked"
        return False
    step["result"] = "nominal_clear"
    return True
