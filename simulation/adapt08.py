"""Online optical offset estimate and downstream closed-loop image displacement."""
from learn07 import HERE, put, args, project_shift, observe, start, np, now, A, json
from scipy.spatial.transform import Rotation
from pathlib import Path

ROOT = HERE / "runs" / "desktop08"
# Inputs to the controller are miscalibrated camera extrinsics, not the fault parameter.
def sensor(obs, fault):
    return dict(
        obs,
        R=(
            np.asarray(obs["R"])
            @ Rotation.from_euler("z", fault, degrees=True).as_matrix()
        ).tolist(),
    )


def angle(u, v):
    return np.degrees(np.arctan2(u[0] * v[1] - u[1] * v[0], np.dot(u, v)))


def estimate(samples):
    p = np.array([s["prior_raw"] for s in samples])
    y = np.array([s["actual_px"] for s in samples])
    return float(
        np.clip(
            -np.degrees(
                np.arctan2((p[:, 0] * y[:, 1] - p[:, 1] * y[:, 0]).sum(), (p * y).sum())
            ),
            -40,
            40,
        )
    )


def shift(s, d, b):
    return project_shift(s, np.asarray(d), b)


def match(obs, goal, b):
    d = np.zeros(3)
    for _ in range(3):
        y = shift(obs, d, b)
        J = np.column_stack(
            [(shift(obs, d + v * 1e-5, b) - y) / 1e-5 for v in np.eye(3)]
        )
        d += np.linalg.pinv(J) @ (goal - y)
        d *= min(1, 0.020 / max(1e-9, np.linalg.norm(d)))
    return d


def predict(obs, d, b):
    return dict(request=d.tolist(), correction=b, predicted=shift(obs, d, b).tolist())


def feedback(before, after, r):
    d = np.array(after["tcp"])[:3, 3] - np.array(before["tcp"])[:3, 3]
    y = np.subtract(after["xy"], before["xy"])
    p = shift(before, d, 0.0)
    z = shift(before, d, r["correction"])
    return dict(
        **r,
        actual_m=d.tolist(),
        actual_px=y.tolist(),
        prior_raw=p.tolist(),
        err=float(np.linalg.norm(y - z)),
        signed_deg=float(angle(z, y)),
        response_mm=float(np.linalg.norm(d - r["request"]) * 1000),
        reliable=bool(
            not before["edge"]
            and not after["edge"]
            and min(np.linalg.norm(p), np.linalg.norm(y)) > 15
        ),
    )


class Learner:
    def __init__(self):
        self.b = 0.0
        self.pending = []
        self.mode = "monitor"

    def update(self, x):
        if not x["reliable"]:
            return "no_usable_signal"
        if self.mode == "validate":
            self.mode = "monitor"
            if x["err"] <= 5:
                return "validated"
            self.b = self.old
            return "reverted"
        if x["err"] <= 5 or abs(x["signed_deg"]) < 8:
            self.pending = []
            return "retain"
        if self.pending and np.sign(self.pending[-1]["signed_deg"]) == np.sign(
            x["signed_deg"]
        ):
            self.old = self.b
            self.b = estimate([self.pending[-1], x])
            self.pending = []
            self.mode = "validate"
            return "updated"
        self.pending = [x]
        return "watch"


def step(s, obs, d, b, fault, dest, idx):
    r = predict(obs, d, b)
    put(dest / f"prior{idx}.json", r)
    kw = args(d)
    try:
        s.check_motion(**kw)
    except ValueError as e:
        return None, dict(status=str(e))
    if s.ops:
        kw["after_operation"] = len(s.ops)
    op = s.dispatch("execute_robot_action", **kw)
    if op["status"] != "completed":
        return None, dict(status=op["status"], reason=op.get("reason"))
    after = sensor(observe(s), fault)
    return after, dict(**feedback(obs, after, r), status="completed")


def episode(learner, mode, i, config, goal, fault, dest):
    t = now()
    dest.mkdir()
    s = start(*config)
    out = dict(
        run=s.run.name,
        mode=mode,
        i=i,
        config=config,
        goal=goal.tolist(),
        correction=learner.b,
        attempts=[],
        success=False,
    )
    try:
        obs = sensor(observe(s), fault)
        out["input"] = obs
        target = np.add(obs["xy"], goal)
        t0 = now()
        for j in range(2):
            tic = now()
            d = match(obs, target - obs["xy"], learner.b)
            plan = now() - tic
            obs, r = step(s, obs, d, learner.b, fault, dest, j)
            out["attempts"].append(dict(**r, planning_s=plan))
            if obs is None:
                break
            e = float(np.linalg.norm(target - obs["xy"]))
            out["attempts"][-1]["distance"] = e
            if j == 0 and mode == "auto":
                tic = now()
                out.update(event=learner.update(r), update_s=now() - tic)
            if e <= 6:
                out["success"] = True
                break
        out.update(body_wall=now() - t0, final=learner.b)
    finally:
        s.close()
        put(dest / "record.json", dict(**out, wall_s=now() - t, sim_s=s.d.time))


def stream():
    dest = ROOT / "stream"
    dest.mkdir()
    policies = {m: Learner() for m in ("none", "auto", "always")}
    rng = np.random.default_rng(8812)
    for i in range(16):
        fault = 20 if i == 1 or 5 <= i < 12 else 0
        xy = rng.uniform([-0.007, -0.127], [0.006, -0.113])
        config = (
            *xy,
            float(rng.uniform(-0.1, 0.1)),
            [0, 0, 0],
            0.08 if i % 2 else -0.08,
            8800 + i,
        )
        th = np.radians((i * 137 + 15) % 360)
        goal = 34 * np.array([np.cos(th), np.sin(th)])
        for mode in rng.permutation(list(policies)).tolist():
            l = policies[mode]
            if mode == "always" and i % 4 == 0:
                # Scheduled calibration has access only to the three executed measurements.
                samples = []
                for j in range(3):
                    sub = dest / f"cal{i}_{j}"
                    sub.mkdir()
                    t = now()
                    s = start(0, -0.12, 0, [0, 0, 0], 0, 8900 + i + j)
                    try:
                        obs = sensor(observe(s), fault)
                        _, r = step(s, obs, A[j], l.b, fault, sub, 0)
                        if r.get("reliable"):
                            samples.append(r)
                    finally:
                        s.close()
                    if j == 2 and samples:
                        l.b = estimate(samples)
                    put(
                        sub / "record.json",
                        dict(
                            run=s.run.name,
                            sample=r,
                            wall_s=now() - t,
                            sim_s=s.d.time,
                            b=l.b,
                        ),
                    )
            print(i, mode, flush=True)
            episode(l, mode, i, config, goal, fault, dest / f"{mode}{i}")


if __name__ == "__main__":
    stream()
