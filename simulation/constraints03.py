"""Same reachable TCP positions across modes. Targets from FK, no grasp tests."""
from cartesian import *

if __name__ == "__main__":
    sim = Sim()
    rng = np.random.default_rng(7421)
    trials = []
    try:
        lo, hi = sim.m.jnt_range[9:16].T
        q0 = sim.d.qpos[9:16].copy()
        while len(trials) < 12:
            q = np.clip(q0 + rng.normal(0, 0.58, 7), lo + 0.015, hi - 0.015)
            if sim.planner.check(sim.d, [q0, q]):
                continue
            R = sim.goal_R(q).copy()
            p = fk(sim.planner.test)[:3, 3].copy()
            record = dict(target_q=q.tolist(), xyz=p.tolist(), R=R.tolist())
            for mode, v in [
                ("rotvec", Rot.from_matrix(R).as_rotvec()),
                ("approach", R[:, 2]),
                ("closing", R[:, 1]),
                ("position", None),
            ]:
                sol = solutions(sim, p, mode, v, 4)
                record[mode] = sol
            trials.append(record)
        put(sim.run / "paired.json", trials)
        print(sim.run.name)
        for k in ["rotvec", "approach", "closing", "position"]:
            print(
                k,
                sum(bool(t[k]["candidates"]) for t in trials),
                sum(len(t[k]["candidates"]) for t in trials),
                sum(t[k]["checked"] for t in trials),
            )
    finally:
        sim.close()
