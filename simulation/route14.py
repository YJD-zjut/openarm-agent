"""Simulation only, opt-in loaded approach diagnostic. No auto-release."""
from bridge11 import Arm, R, np
from limits13 import preflight
from pathlib import Path
import json, time


def intents(folder):
    plans, items, calls, boxes = {}, {}, {}, {}
    for msg in json.loads((folder / "history.json").read_text()):
        for c in msg.get("tool_calls") or []:
            calls[c["id"]] = c["function"]
        if msg["role"] != "tool":
            continue
        fn = calls[msg["tool_call_id"]]
        r = json.loads(msg["content"])
        if "error" in r:
            continue
        a = json.loads(fn["arguments"])
        if "center_xy_m" in r:
            items[r["id"]] = r
        for p in r.get("options", []):
            plans[p["preview_id"]] = (p, items[a["object_id"]])
        if (
            fn["name"] == "execute_grasp_attempt"
            and r.get("status") == "motion_completed"
        ):
            plan, obj = plans[a["preview_id"]]
        if fn["name"] == "place_on_support" and "before" in r:
            # Replay the same localization box on a fresh observation.
            loc = next(
                c
                for c in reversed(list(calls.values()))
                if c["name"] == "locate_object"
                and json.loads(c["arguments"]) == boxes[a["target_id"]]
            )
            return plan, obj, json.loads(loc["arguments"]), r["before"]
        if "center_xy_m" in r:
            boxes[r["id"]] = a


def path(data, goal):
    start = data["eef"]
    p = goal[:2] - start[:2]
    if np.linalg.norm(p) < 0.001:
        raise ValueError("short")
    z = data["agentview_z"]
    K = data["agentview_K"]
    T = data["agentview_T"]
    y, x = np.indices(z.shape)
    pts = (
        np.stack(((x - K[0, 2]) * z / K[0, 0], (y - K[1, 2]) * z / K[1, 1], z), 2)
        @ T[:3, :3].T
        + T[:3, 3]
    )
    normal = np.array([p[1], -p[0]]) / np.linalg.norm(p)
    choices = []
    for offset in (0, 0.04, -0.04, 0.08, -0.08, 0.12, -0.12, 0.16, -0.16):
        mid = start[:2] + p / 2 + offset * normal
        peaks = []
        for a, b in ((start[:2], mid), (mid, goal[:2])):
            v = b - a
            d = pts[:, :, :2] - a
            u = d @ v / (v @ v)
            low = 0.095 / np.linalg.norm(v) if a is not mid else -0.12
            use = (
                (np.linalg.norm(d - u[:, :, None] * v, axis=2) < 0.075)
                & (u > low)
                & (u < 1.12)
                & (z > 0)
                & np.isfinite(pts).all(2)
            )
            if any(
                not np.any(use & (u >= r) & (u < r + 0.12))
                for r in np.arange(low, 1, 0.12)
            ):
                break
            peaks.append(float(pts[use, 2].max()))
        if len(peaks) != 2:
            continue
        top = max(peaks)
        lift = max(top + 0.10, start[2], goal[2])
        points = [np.r_[xy, lift] for xy in (start[:2], mid, goal[:2])]
        if lift > goal[2] + 0.001:
            points.append(goal)
        try:
            preflight(start, points, float(data["base_z"]), float(data["surface"]))
        except ValueError:
            continue
        choices.append(
            (
                sum(np.linalg.norm(b - a) for a, b in zip([start] + points, points)),
                points,
                top,
            )
        )
    if not choices:
        raise ValueError("no_observed_corridor")
    return min(choices, key=lambda c: c[0])[1:]


def trial(key, src):
    plan, obj, loc, before = intents(src)
    s = Arm(dict(initial=int(key[1:]), suite12=key[0], servo="feedback"))
    info = dict(
        key=key,
        run=s.run.name,
        source=src.name,
        plan=plan,
        object=obj,
        box=loc.copy(),
        motion=[],
        result="not_started",
    )
    t = time.monotonic()
    try:
        q = R.from_euler("ZX", [plan["yaw_rad"], np.pi]).as_quat()
        s.plans["replay"] = (
            np.array(plan["contact_m"]),
            q,
            np.array(obj["center_xy_m"]),
        )
        s.grasp("replay")
        s.observe()
        diff = float(np.linalg.norm(s.data["eef"] - before["position_world_m"]))
        info.update(start_diff=diff, initial_gap=s.gap())
        if diff > 0.003:
            raise ValueError("replay_mismatch")
        loc["snapshot_id"] = s.snap
        item = s.measure(**loc)
        goal = np.r_[item["center_xy_m"] + s.carry[0], item["high_m"] + 0.102]
        info.update(
            goal=goal.tolist(), segment=float(np.linalg.norm(goal - s.data["eef"]))
        )
        points, top = path(s.data, goal)
        info.update(points=[p.tolist() for p in points], top=top)
        for p in points:
            if s.gap() < 0.003:
                raise ValueError("suspected_loss")
            s.go(p, q)
            info["motion"].append(s.state())
            if s.gap() < 0.003:
                raise ValueError("suspected_loss")
        info["result"] = "standoff_only"
    except ValueError as exc:
        info["result"] = str(exc)
    finally:
        info.update(steps=int(s.data["steps"]), wall=time.monotonic() - t)
        s.close()
    return info


if __name__ == "__main__":
    root = Path("runs")
    with (root / "detour14.jsonl").open("x") as out:
        for key in ("D8", "D17", "D44", "D39"):
            f = next(
                p
                for p in [root / g / key / "run.json" for g in ["engine13", "resume13"]]
                if p.is_file()
            )
            r = trial(key, root / json.loads(f.read_text())["run"])
            print(json.dumps(r), file=out, flush=True)
