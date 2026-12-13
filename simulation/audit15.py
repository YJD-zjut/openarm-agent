"""Post-run scoring. The simulator configuration only stratifies the experiment."""
import json
from collections import Counter
from pathlib import Path
import numpy as np

root = Path("runs")
colors = ["red", "blue"]


def predict(rows, field):
    means = []
    for color in colors:
        values = [r[field] for r in rows if r["anchor"] == color]
        if not values:
            return None
        means.append(float(np.mean(values)))
    return means


def classify(means, x):
    if means is None or abs(means[0] - means[1]) < 2:
        return "unknown"
    return colors[np.argmin(abs(np.array(means) - x))]


def analyze(phase):
    data = list(
        map(json.loads, (root / f"scope15{phase}.jsonl").read_text().splitlines())
    )
    assert (
        len(data) == len(set((r["seed"], r["width"], r["color"]) for r in data)) == 32
    )
    complete = []
    for r in data:
        p = root / r["run"]
        addr = json.loads((p / "layout.json").read_text())["block0"]
        q = np.load(p / "physics.npz")["qpos"]
        r["lift_mm"] = float(1000 * (q[-1, addr + 2] - q[40, addr + 2]))
        if r["status"] == "completed":
            r["anchor"] = colors[int(r["view"]["rgb"][2] > r["view"]["rgb"][0])]
            r["span"] = min(r["view"]["span"]) * 1000
            complete.append(r)
    seeds = sorted(set(r["seed"] for r in data))
    full = [s for s in seeds if sum(r["seed"] == s for r in complete) == 4]
    info = dict(
        status=Counter(r["status"] for r in data),
        lift=sum(r["lift_mm"] > 50 for r in data),
        wall=sum(r["wall"] for r in data),
        sim=sum(r["t"] for r in data),
        full=full,
        anchor_errors=sum(r["anchor"] != r["color"] for r in complete),
    )
    matched = [r for r in complete if r["seed"] in full]
    for field in ["gap", "span"]:
        info[field + "_mae"] = (
            float(np.mean([abs(r[field] - r["width"]) for r in complete]))
            if complete
            else None
        )
        results = {}
        for name, wr, wb in [
            ("forward", 60, 44),
            ("reverse", 44, 60),
            ("same44", 44, 44),
            ("same60", 60, 60),
        ]:
            group = [
                r for r in matched if r["width"] == (wr if r["color"] == "red" else wb)
            ]
            train = [r for r in group if r["seed"] in seeds[:4]]
            test = [r for r in group if r["seed"] in seeds[4:]]
            means = predict(train, field)
            pooled = predict([r for r in matched if r["seed"] in seeds[:4]], field)
            for mode, m in [
                ("fit", means),
                ("pool", pooled),
                ("frozen", results["forward"]["means"] if results else means),
            ]:
                for r in test:
                    r.setdefault("pred", {})[field + name + mode] = classify(
                        m, r[field]
                    )

            def counts(mode):
                a = [r["pred"][field + name + mode] for r in test]
                return dict(
                    n=len(a),
                    correct=sum(x == r["color"] for x, r in zip(a, test)),
                    unknown=a.count("unknown"),
                )

            results[name] = dict(
                means=means,
                pool=counts("pool"),
                fit=counts("fit"),
                frozen=counts("frozen"),
            )
        info[field] = results
    (root / f"{phase}15_scored.json").write_text(json.dumps(data, indent=2))
    return info


if __name__ == "__main__":
    result = {p: analyze(p) for p in ["test", "local"]}
    (root / "metrics15.json").write_text(json.dumps(result, indent=2))
    for p, d in result.items():
        print(p, {k: v for k, v in d.items() if k not in ["span", "gap"]})
        for x in ("gap", "span"):
            print(x, [(k, v["fit"]) for k, v in d[x].items()])
