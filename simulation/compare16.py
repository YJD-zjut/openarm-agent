"""Counterfactual action switches. No policy access to scores."""
from replay16 import *
import numpy as np


def main():
    d = R / "update16"
    decisions = json.loads((d / "decisions.json").read_text())
    raw = rows("follow16_0.jsonl") + rows("follow16_1.jsonl")
    byid = {r["run"]: r for r in raw}
    c = defaultdict(Counter)
    for r in raw:
        role = (
            "training" if r["seed"] < 1630 else "ref" if r["seed"] < 1632 else "target"
        )
        p = R / r["run"]
        z = json.loads((p / "layout.json").read_text())["block0"] + 2
        q = np.load(p / "physics.npz")["qpos"]
        c[role].update([r["status"]])
        c[role]["lift"] += int(q[-1, z] - q[40, z] > 0.05)
        c[role]["wall"] += r["wall"]
        c[role]["sim"] += r["t"]
    index = {(x["run"], x["channel"], x["task"], x["policy"]): x for x in decisions}
    assert len(index) == len(decisions) == c["target"]["completed"] * 60
    for x in decisions:
        assert all(1630 <= byid[a]["seed"] < 1632 for a in x["refs"])
        if x["policy"] not in ("recent", "updated", "memory_new"):
            continue
        m = byid[x["run"]]["grams"]
        t = x["task"]
        y = index[
            x["run"],
            x["channel"],
            t,
            "memory" if x["policy"] == "memory_new" else "learn",
        ]
        key = t + "/" + x["policy"]
        if x["action"] != y["action"]:
            c[key]["change"] += 1
            c[key][y["action"] + "->" + x["action"]] += 1
            a, b = [reward(r["estimate"], m, t) for r in [y, x]]
            c[key]["better"] += int(b > a)
            c[key]["worse"] += int(b < a)
    (d / "changes.json").write_text(json.dumps(c, indent=2))
    print(dict(c))


if __name__ == "__main__":
    main()
