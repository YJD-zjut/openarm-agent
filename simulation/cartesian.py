"""Task-independent Base TCP constraints. No object or camera inputs."""
from backend import *
from scipy.optimize import least_squares


def solutions(sim, position, mode, vector=None, count=1, next_position=None):
    initial = sim.d.qpos[9:16].copy()
    lo, hi = sim.m.jnt_range[9:16].T
    p = np.asarray(position, float)
    v = None if vector is None else np.asarray(vector, float)
    if mode != "position" and v is None:
        raise ValueError("missing orientation vector")
    if mode == "position" and v is not None:
        raise ValueError("position leaves orientation free")
    R = Rot.from_rotvec(v).as_matrix() if mode == "rotvec" else None
    axis = {"approach": 2, "closing": 1}.get(mode)
    if axis is not None:
        if abs(np.linalg.norm(v) - 1) > 0.002:
            raise ValueError("unit axis required")
        v = v / np.linalg.norm(v)

    def fun(q):
        rot = sim.goal_R(q)
        e = fk(sim.planner.test)[:3, 3] - p
        if axis is not None:
            return np.r_[e, 0.16 * (rot[:, axis] - v)]
        if R is not None:
            return np.r_[e, 0.16 * Rot.from_matrix(rot @ R.T).as_rotvec()]
        return e

    rng = np.random.default_rng(sim.cfg.get("search_seed", 3))
    out = []
    reject = dict(ik=0, collision=0, duplicate=0)
    start = time.perf_counter()
    for i in range(24):
        q0 = initial if i == 0 else rng.uniform(lo, hi)
        sol = least_squares(
            fun,
            np.clip(q0, lo, hi),
            bounds=(lo, hi),
            method="dogbox",
            max_nfev=90,
            gtol=2e-9,
        )
        q = sol.x
        if np.linalg.norm(sol.fun) > 0.0001:
            reject["ik"] += 1
            continue
        if any(np.linalg.norm(q - x) < 0.035 for x in out):
            reject["duplicate"] += 1
            continue
        if sim.planner.check(sim.d, [initial, q]):
            reject["collision"] += 1
            continue
        out.append(q)
        if len(out) == count:
            break
    candidates = []
    for q in out:
        err = fun(q)
        T = fk(sim.planner.test)
        key = uid()
        sim.plans[key] = (sim.snap, len(sim.ops), q, T)
        item = dict(
            plan_id=key,
            T_base_tcp=T.round(6).tolist(),
            position_error_m=float(np.linalg.norm(err[:3])),
            joint_travel_rad=float(np.linalg.norm(q - initial)),
            limit_margin_rad=float(np.minimum(q - lo, hi - q).min()),
            path="sampled_clear",
        )
        if mode != "position":
            item["orientation_residual"] = float(np.linalg.norm(err[3:]) / 0.16)
        if next_position is not None:
            follow = sim.planner.ik(pose(next_position, T[:3, :3]), q)
            item[
                "next_same_rotation_sampled"
            ] = follow is not None and not sim.planner.check(
                sim.d, [initial, q, follow]
            )
        candidates.append(item)
    result = dict(
        candidates=candidates,
        checked=i + 1,
        budget=24,
        rejected=reject,
        elapsed_s=time.perf_counter() - start,
    )
    if not candidates:
        result["error"] = "bounded_search_failed"
    sim.candidates.append(dict(cartesian=result, q=[x.tolist() for x in out]))
    return result
