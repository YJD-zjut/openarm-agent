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
    for i, (_, _, _, color) in enumerate(objs):
        b = "block" + str(i)
        z = q[:, 20 + 7 * i]
        change = z - z[min(40, len(z) - 1)]

        def held(pairs):
            names = {name for pair in pairs if b in pair for name in pair}
            return "front_table" not in names and all(
                "openarm_right_" + s + "_finger_collision" in names
                for s in ["left", "right"]
            )

        flags = [held(p) and h > 0.05 for p, h in zip(c, change)]
        out["objects"].append(
            dict(
                color=color,
                lift_m=float(change[-1]),
                max_lift_m=float(change.max()),
                bilateral_off_table_last_100=int(sum(flags[-100:])),
                held=len(flags) >= 100 and all(flags[-100:]),
            )
        )
    out.update(
        red_lift_hold=any(v["held"] and v["color"] == "red" for v in out["objects"]),
        other_disturbance=any(
            v["max_lift_m"] > 0.005 for v in out["objects"] if v["color"] != "red"
        ),
    )
    (f / "evaluation.json").write_text(json.dumps(out, indent=1))
    return out


if __name__ == "__main__":
    for path in sys.argv[1:]:
        print(evaluate(path))
