import numpy as np
import mujoco as mj
from scipy.optimize import least_squares
from scipy.spatial.transform import Rotation as Rot
from model import pose

TCP = "openarm_right_hand_tcp"


def fk(d):
    b = d.body(TCP)
    return pose(b.xpos, b.xmat.reshape(3, 3))


PADS = {f"openarm_right_{s}_finger_collision" for s in ("left", "right")}


def contact_name(m,i):
    name=m.geom(i).name
    return name.partition("__")[0] if name.startswith("block") else name


def collisions(m, d, allowed=None):
    bad = []
    for c in d.contact:
        a, b = sorted([contact_name(m,i) for i in c.geom])
        if a.startswith("block") and (
            b == "front_table" or (a == allowed and b in PADS)
        ):
            continue
        bad.append((a, b, float(c.dist)))
    return bad


class Planner:
    def __init__(self, m):
        self.allowed = None
        self.payload = None
        self.support = False
        self.clearance = None
        self.m = m
        self.test = mj.MjData(m)

    def ik(self, T, q):
        d = self.test
        m = self.m

        def fun(u):
            d.qpos[9:16] = u
            mj.mj_kinematics(m, d)
            a = fk(d)
            return np.r_[
                a[:3, 3] - T[:3, 3],
                0.16 * Rot.from_matrix(a[:3, :3] @ T[:3, :3].T).as_rotvec(),
            ]

        lo, hi = m.jnt_range[9:16].T
        sol = least_squares(
            fun,
            np.clip(q, lo, hi),
            bounds=(lo, hi),
            method="dogbox",
            max_nfev=90,
            gtol=2e-9,
        )
        if np.linalg.norm(sol.fun) < 0.0001:
            return sol.x

    def check(self, d, path):
        self.test.qpos[:] = d.qpos
        # A rigid sweep on scratch data only. Dynamics never attach the payload.
        if self.payload:
            addr, rel = self.payload
        for a, b in zip(path, path[1:]):
            for q in np.linspace(a, b, 2 + int(np.max(abs(a - b)) / 0.015)):
                self.test.qpos[9:16] = q
                if self.payload:
                    mj.mj_kinematics(self.m, self.test)
                    T = fk(self.test) @ rel
                    self.test.qpos[addr : addr + 7] = np.r_[
                        T[:3, 3], np.roll(Rot.from_matrix(T[:3, :3]).as_quat(), 1)
                    ]
                mj.mj_forward(self.m, self.test)
                bad = collisions(self.m, self.test, self.allowed)
                if self.payload:
                    for c in self.test.contact:
                        if {contact_name(self.m,i) for i in c.geom} == {
                            self.allowed,
                            "front_table",
                        } and (not self.support or c.dist < -0.0015):
                            bad.append(("payload", "support", float(c.dist)))
                if self.clearance and self.payload:
                    barrier, bodies, gap = self.clearance
                    for body in bodies:
                        dist = mj.mj_geomDistance(self.m, self.test, barrier, body, gap, None)
                        if dist < gap:
                            bad.append(("swept_to_barrier_margin", body, float(dist)))
                if bad:
                    return bad
        return []
