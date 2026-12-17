"""Static Panda diagnostic only. No execution interface. All collision search here uses oracle."""
from dataclasses import dataclass
from pathlib import Path
import json, time, hashlib
import numpy as np
import mujoco as mj
from scipy.optimize import least_squares
from scipy.spatial.transform import Rotation as R
from bridge11 import MetricView


@dataclass(frozen=True)
class Request:
    kind: str
    frame: str
    xyz: tuple
    xyzw: tuple

    def target(self):
        if self.kind != "grip_site+hand_orientation" or self.frame != "world_m":
            raise ValueError("explicit TCP required")
        x, r = np.array(self.xyz), np.array(self.xyzw)
        if (
            x.shape != (3,)
            or r.shape != (4,)
            or not np.isfinite(np.r_[x, r]).all()
            or abs(np.linalg.norm(r) - 1) > 1e-7
        ):
            raise ValueError("invalid pose")
        return x, R.from_quat(r)


def samples(path, h):
    yield path[0]
    for a, b in zip(path, path[1:]):
        n = max(1, int(np.ceil(np.linalg.norm(b - a) / h)))
        for i in range(1, n + 1):
            yield a + (b - a) * (i / n)


class Static:
    def __init__(self, xml):
        self.m = m = mj.MjModel.from_xml_path(str(xml))
        self.d = mj.MjData(m)
        self.lo, self.hi = m.jnt_range[:7].T
        assert np.array_equal(m.jnt_qposadr[:7], np.arange(7)) and all(
            m.jnt_limited[:7]
        )
        self.robot = {
            i
            for i in range(m.nbody)
            if m.body(i).name.startswith(("robot0_", "gripper0_", "mount0_"))
        }
        self.hand = m.body("robot0_right_hand").id
        self.site = m.site("gripper0_grip_site").id
        self.checks = 0

    def fk(self, q):
        d = self.d
        d.qpos[:7] = q
        mj.mj_kinematics(self.m, d)
        return d.xpos[self.hand] + d.xmat[self.hand].reshape(
            3, 3
        ) @ self.offset, R.from_matrix(d.xmat[self.hand].reshape(3, 3))

    def reset(self, state):
        d = self.d
        d.qpos[:] = state
        mj.mj_fwdPosition(self.m, d)
        self.offset = d.xmat[self.hand].reshape(3, 3).T @ (
            d.site_xpos[self.site] - d.xpos[self.hand]
        )

    def ik(self, q, t):
        # OpenArm plan.Planner.ik residual and bounded solver, Panda tool frame.
        def err(u):
            x, r = self.fk(u)
            return np.r_[x - t[0], 0.16 * (r * t[1].inv()).as_rotvec()]

        s = least_squares(
            err,
            np.clip(q, self.lo, self.hi),
            bounds=(self.lo, self.hi),
            method="dogbox",
            max_nfev=90,
            gtol=2e-9,
        )
        return s.x, np.linalg.norm(s.fun[:3]) * 1000, np.linalg.norm(s.fun[3:]) / 0.16

    def hits(self, q):
        self.checks += 1
        if not np.all((q >= self.lo) & (q <= self.hi)):
            return ["range"]
        d, m = self.d, self.m
        d.qpos[:7] = q
        mj.mj_fwdPosition(m, d)
        out = set()
        for c in d.contact:
            a, b = m.geom_bodyid[c.geom]
            if a not in self.robot and b not in self.robot:
                continue
            kind = "self" if a in self.robot and b in self.robot else "environment"
            out.add(f"{kind}:{m.body(a).name}/{m.body(b).name}:{c.geom[0]}/{c.geom[1]}")
        return sorted(out)

    def inspect(self, path, h=0.003):
        points = list(samples(path, h))
        hits = [(i, p) for i, q in enumerate(points) if (p := self.hits(q))]
        return dict(
            n=len(points),
            hit_samples=len(hits),
            first=hits[:1],
            pairs=sorted({v for _, ps in hits for v in ps}),
            length_rad=sum(np.linalg.norm(a - b) for a, b in zip(path, path[1:])),
            nodes=np.array(path).tolist(),
        )

    def connect(self, a, b):
        # motion10.connect backend adapted to Panda limits and independent recheck.
        from ompl import base as ob, geometric as og

        space = ob.RealVectorStateSpace(7)
        limits = ob.RealVectorBounds(7)
        for i in range(7):
            limits.setLow(i, float(self.lo[i]))
            limits.setHigh(i, float(self.hi[i]))
        space.setBounds(limits)
        ss = og.SimpleSetup(space)

        def arr(s):
            return np.array([s[i] for i in range(7)])

        ss.setStateValidityChecker(lambda s: not self.hits(arr(s)))
        si = ss.getSpaceInformation()
        si.setStateValidityCheckingResolution(0.012 / space.getMaximumExtent())
        nodes = []
        for q in (a, b):
            v = space.allocState()
            for i in range(7):
                v[i] = float(q[i])
            nodes.append(v)
        ss.setStartAndGoalStates(*nodes)
        planner = og.RRTConnect(si)
        planner.setRange(0.14)
        ss.setPlanner(planner)
        ss.solve(1.0)
        if not ss.haveExactSolutionPath():
            return dict(status="no_exact_solution")
        path = [arr(v) for v in ss.getSolutionPath().getStates()]
        assert np.allclose(path[0], a) and np.allclose(path[-1], b)
        report = self.inspect(path)
        return dict(
            report, status="recheck_collision" if report["pairs"] else "sample_clear"
        )


def archived(root, key):
    p = Path((root / ("a11-attempt-" + key)).read_text().splitlines()[-1])

    def rows(name):
        return [json.loads(l) for l in (p / name).read_text().splitlines()]

    return (
        p,
        rows("control/audit.jsonl"),
        np.array([x["state"] for x in rows("evaluation/trace.jsonl")]),
    )


def cloud(packet):
    cams = {}
    for c in ("agentview", "robot0_eye_in_hand"):
        k = packet[c + "_K"]
        v = MetricView(
            packet[c],
            packet[c + "_z"],
            packet[c + "_T"],
            dict(fx=k[0, 0], fy=k[1, 1], ppx=k[0, 2] + 0.5, ppy=k[1, 2] + 0.5),
            "initial",
            c,
            "libero",
            "world",
        )
        cams[c] = v.xyz[v.valid]
    return cams


def solve(s, state, request):
    start = time.perf_counter()
    s.reset(state)
    q = state[:7]
    assert not s.hits(q)
    t = request.target()
    results = dict(request=vars(request), start=q.tolist(), ik=[], via={}, oracle=True)
    rng = np.random.default_rng(17)
    first = None
    for seed in [q, (s.lo + s.hi) / 2, *rng.uniform(s.lo, s.hi, (6, 7))]:
        begin = time.perf_counter()
        u, mm, rad = s.ik(seed, t)
        row = dict(seed=seed.tolist(), mm=mm, rad=rad, ik_s=time.perf_counter() - begin)
        if np.hypot(mm, 160 * rad) < 0.1:
            row.update(goal=u.tolist(), end_hits=s.hits(u), direct=s.inspect([q, u]))
            assert np.linalg.norm(s.d.site_xpos[s.site] - t[0]) < 1e-4
            if first is None and not row["end_hits"]:
                first = u
        results["ik"].append(row)
    if first is not None:
        for direction in np.r_[np.eye(3), -np.eye(3)]:
            delta = 0.08 * direction
            via, mm, rad = s.ik(first, (t[0] + delta, t[1]))
            row = dict(mm=mm, rad=rad)
            if np.hypot(mm, 160 * rad) < 0.1:
                row.update(s.inspect([q, via, first]))
            results["via"][str(delta.tolist())] = row
        if s.inspect([q, first])["pairs"]:
            begin = time.perf_counter()
            results["rrt"] = s.connect(q, first)
            results["rrt"]["seconds"] = time.perf_counter() - begin
    results["seconds"] = time.perf_counter() - start
    return results


def main():
    from ompl import util

    util.RNG.setSeed(17)
    out = {}
    for key, index, a, b in [
        ("K1", 1, 10, 32),
        ("K1W", 1, 10, 43),
        ("K1W", 2, 43, 57),
        ("K1W", 2, 10, 57),
    ]:
        p, rows, states = archived(Path("../../R01"), key)
        s = Static(p / "actual.xml")
        states = states[:, 1 : 1 + s.m.nq]
        cmd = rows[index]["cmd"]
        req = Request(
            "grip_site+hand_orientation",
            "world_m",
            tuple(cmd["xyz"]),
            tuple(cmd["quat"]),
        )
        row = solve(s, states[a - 1], req)
        row["historical_contacts"] = {}
        for i in range(a, b + 1):
            s.reset(states[i - 1])
            pairs = s.hits(states[i - 1, :7])
            if pairs:
                row["historical_contacts"][i] = pairs
        row["checks"] = s.checks
        row["source"] = p.name
        row["xml_sha256"] = hashlib.sha256((p / "actual.xml").read_bytes()).hexdigest()
        if a == 10:
            packet = np.load(p / "1.npz")
            assert packet["steps"] == 10
            row["visible_only"] = {
                k: dict(
                    points=len(v),
                    nearest_mm=np.linalg.norm(v - req.xyz, axis=1).min() * 1000,
                )
                for k, v in cloud(packet).items()
            }
        out[f"{key}-{a}-{b}"] = row
        print(
            key,
            a,
            b,
            round(row["seconds"], 3),
            [
                (r["direct"]["hit_samples"], len(r["end_hits"]))
                if "direct" in r
                else "miss"
                for r in row["ik"]
            ],
            [v.get("hit_samples") for v in row["via"].values()],
            row.get("rrt", {}).get("status"),
            row["historical_contacts"],
        )
    Path("shadow.json").write_text(json.dumps(out, indent=1, allow_nan=False) + "\n")


if __name__ == "__main__":
    import sys

    sys.path.append("../../../v10/venv/lib/python3.10/site-packages")
    main()
