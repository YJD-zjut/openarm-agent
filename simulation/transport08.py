"""Bounded yaw relaxation for placement with unconstrained in-plane orientation."""
import numpy as np
from scipy.spatial.transform import Rotation
from plan import pose, Planner, mj


def routes(m, start, R, xy, z, seed, planner, log, height=.05, hybrid=False):
    """Same waypoint heights, joint bounds and IK tolerances as place()."""
    for deg in [0, 10, -10, 20, -20, 30, -30, 45, -45]:
        rot = Rotation.from_euler("z", deg, degrees=True).as_matrix() @ R
        step = dict(yaw_delta_deg=deg)
        log.append(step)
        u = planner.ik(pose([*xy, z + height + .071], rot), seed)
        if u is None:
            step["result"] = "transport_ik"
            continue
        q = planner.ik(pose([*xy, z + height - .01055], rot), u)
        if q is None:
            step["result"] = "support_ik"
            continue
        proxy = Planner(m)
        proxy.clearance = getattr(planner,"clearance",None)
        proxy.allowed, proxy.payload = planner.allowed, planner.payload
        if hybrid:
            from motion10 import connect
            route = connect(proxy, start, seed.copy(), u, seconds=2)
            step["carry"] = route
            if not route["path"]:
                step["result"] = "carry_blocked"
                continue
        elif proxy.check(start, [seed, u]):
            step["result"] = "carry_blocked"
            continue
        proxy.support = True
        if proxy.check(start, [u, q]):
            step["result"] = "lower_blocked"
            continue
        after = mj.MjData(m)
        after.qpos[:] = proxy.test.qpos
        after.qpos[16:18] = 0.044
        proxy.allowed = proxy.payload = None
        if proxy.check(after, [q, u]):
            step["result"] = "withdraw_blocked"
            continue
        step["result"] = "nominal_clear"
        return u, q
    return None
