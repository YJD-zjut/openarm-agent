import numpy as np
import mujoco as mj
from scipy.optimize import least_squares
from scipy.spatial.transform import Rotation as Rot
from model import pose

TCP = "openarm_right_hand_tcp"


def fk(d):
    b = d.body(TCP)
    return pose(b.xpos, b.xmat.reshape(3, 3))


def collisions(m, d):
    bad = []
    for c in d.contact:
        a, b = sorted([m.geom(i).name for i in c.geom])
        if a.startswith("block") and (b == "front_table" or "finger" in b):
            continue
        bad.append((a, b, float(c.dist)))
    return bad


class Planner:
    def __init__(self, m):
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
        for a, b in zip(path, path[1:]):
            for q in np.linspace(a, b, 2 + int(np.max(abs(a - b)) / 0.015)):
                self.test.qpos[9:16] = q
                mj.mj_forward(self.m, self.test)
                bad = collisions(self.m, self.test)
                if bad:
                    return bad
        return []
