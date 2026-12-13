"""Offline simulation measurement audit. Never called from motion execution."""
from pathlib import Path
import numpy as np
from PIL import Image
from collections import Counter, defaultdict
import json, hashlib

R = Path("runs")


def read(p):
    return json.loads(p.read_text())


def rows(name):
    return list(map(json.loads, (R / f"load15b{name}.jsonl").read_text().splitlines()))


def signals(gap, err):
    x, z = err[0], err[4]
    return dict(
        gap=gap,
        j1=x,
        ratio=x / z if abs(z) >= 1e-4 else None,
        mm=round(gap),
        coarse=round(x / 0.0005) * 0.0005,
    )


def images(r):
    d = R / r["run"]
    for f in d.glob("*.json"):
        snap = read(f)
        if (
            isinstance(snap, dict)
            and "frames" in snap
            and snap.get("operation_number") == 0
        ):
            a = [
                np.asarray(
                    Image.open(d / snap["frames"][n]["components"]["image"]), int
                )
                for n in ["d415", "d435"]
            ]
            if all(
                hashlib.sha256(im.astype("uint8").tobytes()).hexdigest() == r[n + "rgb"]
                for im, n in zip(a, ["d415", "d435"])
            ):
                return np.stack(a)
    raise ValueError(r["run"])


def main():
    ref = [r for r in rows("dev") if r["gain"] == 3 and r["status"] == "completed"]
    assert len(ref) == 4
    by_mass = {
        m: [signals(r["gap"], r["err"]) for r in ref if r["grams"] == m]
        for m in [40, 120]
    }
    means = {
        k: [float(np.mean([y[k] for y in a])) for a in by_mass.values()]
        for k in by_mass[40][0]
    }
    pairs = defaultdict(list)
    data = rows("test")
    assert (
        len(data) == 96
        and len({tuple(x[k] for k in ["seed", "width", "grams", "gain"]) for x in data})
        == 96
    )
    for r in data:
        p = R / r["run"]
        addr = read(p / "layout.json")["block0"]
        with np.load(p / "physics.npz") as d:
            r["dz"] = float(d["qpos"][-1, addr + 2] - d["qpos"][40, addr + 2])
        if r["status"] == "completed":
            r["answer"] = {}
            for k, y in signals(r["gap"], r["err"]).items():
                a, b = means[k]
                r["answer"][k] = (
                    None
                    if y is None or a == b or y == (a + b) / 2
                    else (40 if abs(y - a) < abs(y - b) else 120)
                )
        pairs[r["seed"], r["width"], r["gain"]].append(r)
    graph = defaultdict(Counter)
    audit = Counter()
    for (seed, w, g), pair in pairs.items():
        a, b = pair
        assert a["grams"] != b["grams"]
        for k in [
            "view",
            "d415rgb",
            "d435rgb",
            "d415depth",
            "d435depth",
            "d415mm",
            "d435mm",
        ]:
            audit[k] += int(a.get(k) == b.get(k))
        diff = np.abs(images(a) - images(b))
        audit["max_channel_delta"] = max(audit["max_channel_delta"], int(diff.max()))
        audit["max_different_pixels_two_views"] = max(
            audit["max_different_pixels_two_views"], int((diff.max(-1) > 0).sum())
        )
        counts = graph[f"{w}_{g}"]
        for r in pair:
            counts[r["status"]] += 1
            counts["lift"] += int(r["dz"] > 0.05)
        if all("answer" in r for r in pair):
            counts["pairs"] += 1
            for k in means:
                counts[k + "_both"] += int(
                    all(r["answer"][k] == r["grams"] for r in pair)
                )
                counts[k + "_correct"] += sum(
                    r["answer"][k] == r["grams"] for r in pair
                )
                counts[k + "_unknown"] += sum(r["answer"][k] is None for r in pair)
    result = dict(
        centroids=means,
        identical=audit,
        cells=graph,
        wall=sum(x["wall"] for x in data),
        sim=sum(x["t"] for x in data),
    )
    for f, o in [("load_scores", result), ("load_cases", data)]:
        (R / f"{f}15b.json").write_text(json.dumps(o, indent=2))
    print(json.dumps(result))


if __name__ == "__main__":
    main()
