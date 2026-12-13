"""Local physics smoke test with known fixture. Not an Agent trial."""
import time
import mujoco.viewer
from model import *
from plan import *

m = make({}, backdrop=True)
d = mj.MjData(m)
P = Planner(m)
R = axes @ Rot.from_euler("x", 180, degrees=True).as_matrix()
q = P.ik(pose([0.329, -0.12, 0.369], R), [0.65, 0.28, -0.66, 1.18, 0.57, -0.45, -1.55])
pre = P.ik(pose([0.329, -0.12, 0.45], R), q)
with mujoco.viewer.launch_passive(m, d, show_left_ui=False, show_right_ui=False) as ui:
    ui.cam.lookat[:] = [0.24, -0.05, 0.46]
    ui.cam.distance = 1.14
    ui.cam.azimuth = 138
    ui.cam.elevation = -22
    while ui.is_running():
        mj.mj_resetData(m, d)
        d.qpos[:18] = [0, 0, 0, 1.57, 0, 0, 0, 0.044, 0.044] * 2
        d.ctrl[:] = d.qpos[np.r_[0:8, 9:17]]
        mj.mj_forward(m, d)
        bad = P.check(d, [d.qpos[9:16], pre, q])
        if bad:
            raise RuntimeError(bad)
        for u, f, n in [
            (pre, 0.044, 3000),
            (q, 0.044, 1200),
            (q, 0.012, 800),
            (pre, 0.012, 1500),
            (pre, 0.012, 3200),
            (q, 0.012, 1500),
            (q, 0.044, 800),
            (pre, 0.044, 1400),
        ]:
            a = d.ctrl[8:].copy()
            start = time.monotonic()
            for i in range(n + 400):
                t = min(i / n, 1)
                d.ctrl[8:] = a + (np.r_[u, f] - a) * t * t * (3 - 2 * t)
                mj.mj_step(m, d)
                allowed = "block0" if f == 0.012 or a[-1] == 0.012 else None
                if collisions(m, d, allowed):
                    raise RuntimeError(collisions(m, d, allowed))
                if i % 16 == 0:
                    if not ui.is_running():
                        raise SystemExit
                    ui.sync()
                    time.sleep(max(0, start + i * 0.001 - time.monotonic()))
