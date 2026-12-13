"""Offline scoring. No path from this module into decisions14."""
from pathlib import Path
from collections import Counter
from scipy.spatial.transform import Rotation
import json, numpy as np

base = Path("runs/identity14")
logs = Path("runs/decisions14")


def read(p):
    return json.loads(p.read_text())


def labels(i, base=base, names=("alphabet_soup", "tomato_sauce")):
    f = base / str(i)
    views = read(f / "cameras.json")
    xyz = read(f / "oracle.json")["xyz"]
    if "alphabet_soup_1" in xyz:
        assert abs(xyz["alphabet_soup_1"][2] - 0.038) < 0.003
    result = {}
    for cam, cfg in views.items():
        uv = {}
        for k in names:
            q = (
                Rotation.from_quat(np.roll(cfg["quat"], -1))
                .inv()
                .apply(np.array(xyz[k + "_1"]) - cfg["pos"])
            )
            assert q[2] < 0
            x = 0.5 - 0.5 * q[0] / q[2] / np.tan(np.deg2rad(cfg["fovy"] / 2))
            assert 0.05 < x < 0.95
            uv[k.replace("_", " ")] = x
        assert min(uv.values()) < 0.5 < max(uv.values())
        current = {k: "L" if u < 0.5 else "R" for k, u in uv.items()}
        assert not result or result == current
        result = current
    return result


def main():
    rows = [json.loads(s) for s in (logs / "log.jsonl").read_text().splitlines()]
    assert len(rows) == 320 and read(logs / "freeze.json")["order"] == [
        [r[k] for k in ["scene", "target", "view", "prior"]] for r in rows
    ]
    d = {(r["scene"], r["target"], r["view"], r["prior"]): r["pred"] for r in rows}
    assert len(d) == 320
    stats = {}
    pairs = []
    for i in range(16):
        for t, y in labels(i).items():
            a = d[i, t, "first", "none"]
            e = dict(scene=i, target=t, truth=y, first=a)
            for v in ("far", "close", "side"):
                for key, p in [
                    ("blind", "none"),
                    ("right", y),
                    ("wrong", "L" if y == "R" else "R"),
                    ("carry", a if a in ("L", "R") else "none"),
                ]:
                    e[v + "_" + key] = d[i, t, v, p]
            pairs.append(e)
    for field in list(pairs[0])[3:]:
        c = Counter()
        for e in pairs:
            y = e["truth"]
            a = e["first"]
            p = e[field]
            c["correct"] += int(p == y)
            c["wrong"] += int(p in ("L", "R") and p != y)
            c["unknown"] += int(p == "U")
            c["invalid"] += int(p == "invalid")
            c["corrected"] += int(a in ("L", "R") and a != y and p == y)
            c["damaged"] += int(a == y and p in ("L", "R") and p != y)
            c["lost"] += int(a == y and p != y)
        stats[field] = dict(c)
    stats["cost"] = dict(
        wall=sum(r["wall"] for r in rows),
        input=sum(r["usage"]["prompt_tokens"] for r in rows if r["usage"]),
        output=sum(r["usage"]["completion_tokens"] for r in rows if r["usage"]),
        cache=sum(
            r["usage"]["prompt_tokens_details"]["cached_tokens"]
            for r in rows
            if r["usage"]
        ),
    )
    (logs / "scores.json").write_text(json.dumps(stats, indent=2))
    (logs / "pairs.json").write_text(json.dumps(pairs, indent=2))
    for k, v in stats.items():
        print(k, *v.values())


if __name__ == "__main__":
    main()
