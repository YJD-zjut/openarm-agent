"""Private sampling. Never passed into model messages."""
from backend import *


def instant(s):
    return dict(
        t=float(s.d.time),
        sample=len(s.trace),
        qpos=s.d.qpos.tolist(),
        qvel=s.d.qvel.tolist(),
        ctrl=s.d.ctrl.tolist(),
        contacts=s.contacts(),
        operation=len(s.ops),
        locked=s.locked,
    )


def follow(s):
    start = time.perf_counter()
    t1 = instant(s)
    u = s.d.ctrl.copy()
    reason = "already_stopped" if s.locked else None
    if not reason:
        try:
            s.step(round(1.2 / s.m.opt.timestep))
        except ValueError as exc:
            reason = str(exc)
            s.locked = True
    t2 = instant(s)
    assert np.array_equal(u, s.d.ctrl)
    put(
        s.run / "window.json",
        dict(
            T0=getattr(s, "ends", []),
            T1=t1,
            T2=t2,
            interrupted=reason,
            follow_wall_s=time.perf_counter() - start,
        ),
    )
