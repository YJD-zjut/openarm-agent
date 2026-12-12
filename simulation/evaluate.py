"""Post-run privileged evaluator, never imported by agent.py."""
import json, sys
from pathlib import Path
import numpy as np


def read(p):
    return json.loads(p.read_text())


def evaluate(folder):
    f = Path(folder)
    t = np.load(f / "physics.npz")
    q = t["qpos"]
    c = read(f / "contacts.json")
    objs = read(f / "config.json").get("objects", [[0, -0.12, 0, "red"]])
    ops = read(f / "operations.json")
    responses = [read(p) for p in f.glob("*.response.json")]
    stats = {
        k: sum((r.get("usage") or {}).get(k, 0) for r in responses)
        for k in ["prompt_tokens", "completion_tokens"]
    }
    out = dict(
        run=f.name,
        simulation=True,
        requests=len(responses),
        tokens=stats,
        seconds=float(t["time"][-1]),
        steps=len(ops),
        receipts=[o["status"] for o in ops],
        objects=[],
    )
    cfg = read(f / "config.json")
    layout = read(f / "layout.json") if (f / "layout.json").exists() else None
    if layout is None:
        from model import make

        m = make(cfg)
        layout = {
            f"block{i}": int(m.jnt_qposadr[m.body(f"object{i}").jntadr[0]])
            for i in range(len(objs))
        }
    for i, (_, _, _, color) in enumerate(objs):
        b = "block" + str(i)
        addr = layout[b]
        pos = q[:, addr : addr + 3]
        z = pos[:, 2]
        change = z - z[min(40, len(z) - 1)]

        def held(pairs):
            names = {name for pair in pairs if b in pair for name in pair}
            return "front_table" not in names and all(
                "openarm_right_" + s + "_finger_collision" in names
                for s in ["left", "right"]
            )

        flags = [held(p) and h > 0.05 for p, h in zip(c, change)]
        streak = best = 0
        for ok in flags:
            streak = streak + 1 if ok else 0
            best = max(streak, best)
        stable = (
            len(c) >= 100
            and all(
                {name for pair in pairs if b in pair for name in pair}
                == {b, "front_table"}
                for pairs in c[-100:]
            )
            and np.max(np.linalg.norm(pos[-100:] - pos[-1], axis=1)) < 0.002
        )
        dist = (
            float(np.linalg.norm(pos[-1, :2] - cfg["zone"])) if "zone" in cfg else None
        )
        stages = read(f / "stages.json")
        released = next(
            (
                a
                for a in reversed(stages)
                if a["label"] == "release" and "actual_tcp" in a
            ),
            None,
        )
        retreat = bool(
            released
            and ops
            and ops[-1]["actual_after"]["tcp_pose"]["T_base_tcp"][2][3]
            - released["actual_tcp"][2][3]
            > 0.04
        )
        out["objects"].append(
            dict(
                color=color,
                block=b,
                hold_samples_max=best,
                stable_support=bool(stable),
                zone_error_m=dist,
                retreat=retreat,
                placed=bool(
                    dist is not None
                    and dist <= 0.015
                    and best >= 100
                    and stable
                    and retreat
                ),
                excursion_m=float(
                    np.max(np.linalg.norm(pos - pos[min(40, len(pos) - 1)], axis=1))
                ),
                lift_m=float(change[-1]),
                max_lift_m=float(change.max()),
                bilateral_off_table_last_100=int(sum(flags[-100:])),
                held=len(flags) >= 100 and all(flags[-100:]),
            )
        )
    out.update(
        placed=any(v["placed"] and v["color"] == "red" for v in out["objects"]),
        red_lift_hold=any(v["held"] and v["color"] == "red" for v in out["objects"]),
        other_disturbance=any(
            v["excursion_m"] > 0.005 for v in out["objects"] if v["color"] != "red"
        ),
    )
    (f / "evaluation.json").write_text(json.dumps(out, indent=1))
    return out


if __name__ == "__main__":
    for path in sys.argv[1:]:
        print(evaluate(path))
