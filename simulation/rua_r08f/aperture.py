"""Optional MoveIt Grasps width candidates on OpenArm in isolated simulation.

Use only the caller's calibrated visible surface and nominal mimic model to
propose slide positions. A candidate can never override the writer's checks.
"""
import numpy as np
from plan import mj
from rua_r08m.foundation.grip import prism


def span(item,yaw_deg):
    x,y=item['span']
    angle=np.deg2rad(yaw_deg)
    if not np.isfinite([x,y,angle]).all() or min(x,y)<=0:
        raise ValueError('invalid projected footprint')
    return float(x*abs(np.sin(angle))+y*abs(np.cos(angle)))


def offers(item,yaw_deg):
    """MoveIt TwoFingerGraspGenerator L202–242, TwoFingerGraspData L89–105.

    Apply the original OpenArm orientation family's per-side opening
    allowance at 78 mm. These are extra options only after the existing
    full-open pass. Keep the same closed and fully open directives.
    """
    projected=span(item,yaw_deg)
    if item.get('edge') or not .036<=projected<=.078:return []
    low,high=prism(0.)
    offset=high[1]-low[1]
    maximum=offset+2*.044
    pad=(maximum-.078)*.5
    floor=max(offset+2*.012,projected+2*pad)
    if floor>=maximum:return []
    return [dict(fraction=f,slide_m=float((floor+(maximum-floor)*f-offset)/2),
                 yaw_deg=float(yaw_deg),projection_m=projected,
                 allowance_per_side_m=float(pad)) for f in (.5,0.)]


def check_opening(m,d,p,above,q,u,slide):
    """Preposition at fixed arm pose, then check both legs with that opening.

    Independent scratch data only. Use native contact exclusions, bounds
    and the planner's original per-edge sampling and the same mirror pose.
    """
    if (not .012<slide<.044 or p.allowed is not None or p.payload is not None
            or p.support or not np.isfinite(d.qpos[16:18]).all()):
        raise ValueError('unsupported initial hand state')
    scratch=mj.MjData(m)
    scratch.qpos[:]=d.qpos
    # Keep at least the existing number of sweep subdivisions. Nominal
    # slider travel also has a direct metric scale. 1 mm = one millimetre
    # step in area.sample_points, no interpretation as a collision margin.
    start=d.qpos[16:18].copy()
    for pos in np.linspace(start,[slide]*2,2+int(np.max(abs(start-slide))/.001)):
        scratch.qpos[16:18]=pos
        if (bad:=p.check(scratch,[above,above])):
            return dict(stage='preshape',obstacle=bad[0])
    if (bad:=p.check(scratch,[above,q])):
        return dict(stage='alignment',obstacle=bad[0])
    if (bad:=p.check(scratch,[q,u])):
        return dict(stage='return',obstacle=bad[0])
    return dict(stage='clear')
