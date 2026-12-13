"""Frozen evaluations of a sensorimotor update driven by RGB-D and encoders."""
from active06 import HOME, Sim, HERE, put, np, time, json
from backend import fk
from vision import K
from scipy.spatial.transform import Rotation

ROOT = HERE / "runs" / "desktop07"
now = time.perf_counter
k = K["d435"]
F = np.array([k["fx"], k["fy"]])
C = np.array([k["ppx"], k["ppy"]])
A = (
    np.array(
        [[16, 0, 0], [0, 16, 0], [0, 0, 16], [-16, 0, 0], [0, -16, 0], [0, 0, -16]]
    )
    / 1000
)
CENTRE = np.array([0.012, 0.040, 0.012])
# Known initial joint posture; no target information used to position the arm.
def args(a):
    return dict(
        action="move_relative",
        frame="base",
        translation_m=a.tolist(),
        rotation_vector_rad=[0, 0, 0],
        assessment=dict(holding_state="empty", reason="visual calibration"),
    )


def observe(s):
    sid = s.get_robot_snapshot()["snapshot_id"]
    im, z, T = s.frames["d435"]
    r, g, b = im.astype(float).transpose(2, 0, 1)
    y, x = np.where((r > 45) & (r > 1.8 * g) & (r > 1.8 * b) & (z > 0))
    if len(x) < 100:
        raise ValueError("lost feature")
    return dict(
        snapshot=sid,
        xy=[float(x.mean() + 0.5), float(y.mean() + 0.5)],
        depth=float(np.median(z[y, x])),
        pixels=len(x),
        edge=bool(x.min() == 0 or x.max() == 639 or y.min() == 0 or y.max() == 479),
        R=T[:3, :3].tolist(),
        tcp=fk(s.d).tolist(),
    )


def project_shift(obs, d, roll):
    # A fault in the estimator's assumed optical roll only. No renderer change.
    R = np.array(obs["R"]) @ Rotation.from_euler("z", roll, degrees=True).as_matrix()
    p = np.array(obs["xy"])
    xyz = np.r_[(p - C) / F, 1.0] * obs["depth"] - R.T @ d
    return xyz[:2] / xyz[2] * F + C - p


def fit(memory, roll):
    X = np.array([r["actual"] for r in memory])
    Y = np.array([r["shift"] for r in memory])
    base = np.array(
        [project_shift(r["pre"], np.array(r["actual"]), roll) for r in memory]
    )
    return np.linalg.solve(X.T @ X + np.eye(3) * 1e-6, X.T @ np.hstack([Y, Y - base]))


def forecasts(obs, d, models):
    out = {}
    for roll in (0, 20):
        base = project_shift(obs, d, roll)
        out["geo" + str(roll)] = base.tolist()
        for n, m in models.items():
            raw, err = np.split(d @ m[roll], 2)
            if not roll:
                out["local" + str(n)] = raw.tolist()
            out[f"hybrid{roll}_{n}"] = (base + err).tolist()
    return out


def start(u, v, yaw, offset, angle, seed):
    s = Sim(dict(objects=[[u, v, yaw, "red"]], seed=seed))
    s.move(np.array(HOME), 0.044, "common")
    a = args(CENTRE + np.array(offset))
    a["rotation_vector_rad"] = [0, 0, angle]
    q = s.solve(a)[1]
    s.move(q, 0.044, "view")
    return s


def transition(config, actions, models, folder, train=False):
    t = now()
    folder.mkdir()
    s = start(*config)
    put(folder / "run.json", dict(run=s.run.name, config=config))
    try:
        pre = observe(s)
        feasible = {}
        for j in actions:
            try:
                s.check_motion(**args(A[j]))
                feasible[j] = True
            except ValueError:
                feasible[j] = False
        tic = now()
        estimates = {j: forecasts(pre, A[j], models) for j in actions if feasible[j]}
        plan = dict(
            pre=pre, feasible=feasible, predictions=estimates, predict_s=now() - tic
        )
        if not train:
            # Aim at a new, pre-specified reticle, blind to every candidate outcome.
            goal = GOALS[config[-1] - 7100]
            plan["goal"] = goal
            plan["choices"] = {
                m: min(
                    sorted(estimates),
                    key=lambda j: np.linalg.norm(
                        np.add(pre["xy"], estimates[j][m]) - goal
                    ),
                )
                for m in next(iter(estimates.values()), {})
            }
        put(folder / "prior.json", plan)
        rows = []
        # Execute only one counterfactual per independent reset.
        j = actions[0]
        if feasible[j]:
            tic = now()
            o = s.dispatch("execute_robot_action", **args(A[j]))
            result = dict(status=o["status"], execute_s=now() - tic)
            if o["status"] == "completed":
                post = observe(s)
                d = np.array(post["tcp"])[:3, 3] - np.array(pre["tcp"])[:3, 3]
                result.update(
                    pre=pre,
                    post=post,
                    actual=d.tolist(),
                    shift=np.subtract(post["xy"], pre["xy"]).tolist(),
                )
                rows.append(result)
        else:
            result = dict(status="infeasible")
        put(folder / "result.json", result)
        return rows
    finally:
        s.close()
        put(folder / "cost.json", dict(wall_s=now() - t, sim_s=s.d.time))


GOALS = [
    [320, 230],
    [400, 180],
    [380, 150],
    [320, 205],
    [395, 210],
    [355, 235],
    [350, 160],
    [390, 220],
]


def study():
    dest = ROOT / "mapping"
    dest.mkdir(parents=True)
    mem = []
    models = {}
    log = []
    for i, j in enumerate([0, 1, 2, 3, 4, 5]):
        rows = transition(
            (0, -0.12, 0, [0, 0, 0], 0, 7000 + i), [j], models, dest / f"t{i}", True
        )
        mem.extend(rows)
        if rows:
            t = now()
            models[len(mem)] = {r: fit(mem, r) for r in (0, 20)}
            log.append(
                dict(
                    count=len(mem),
                    fit_s=now() - t,
                    weights={r: m.tolist() for r, m in models[len(mem)].items()},
                )
            )
            put(dest / "updates.json", log)
    models = {n: m for n, m in models.items() if n in [1, 3, 6]}
    rng = np.random.default_rng(711)
    for i in range(8):
        u, v, yaw = rng.uniform([-0.011, -0.132, -0.19], [0.009, -0.109, 0.19])
        offset = [0, 0, 0] if i < 4 else [-0.009, 0.006, 0.008]
        config = (
            u,
            v,
            yaw,
            offset,
            0 if i < 4 else (-0.15 if i % 2 else 0.15),
            7100 + i,
        )
        print("heldout", i, flush=True)
        for j in range(6):
            transition(
                config,
                [j] + [k for k in range(6) if k != j],
                models,
                dest / f"e{i}_{j}",
            )


if __name__ == "__main__":
    study()
