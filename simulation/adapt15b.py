"""Only reference masses are disclosed at fit. Other labels used after prediction."""
from score15b import *


def fit():
    data = rows("dev")
    assert len(data) == 8 and all(x["status"] == "completed" for x in data)
    X = np.array([[1, r["err"][0] * 1e6, r["err"][4] * 1e6] for r in data])
    y = [r["grams"] for r in data]
    beta = {
        str(n): np.linalg.lstsq(X[:, :n], y, rcond=None)[0].tolist() for n in [2, 3]
    }
    refs = [
        np.mean(
            [
                r["err"][0] / r["err"][4]
                for r in data
                if r["grams"] == v and r["gain"] == 3
            ]
        )
        for v in (40, 120)
    ]
    return beta, refs


def predict(err, model):
    beta, (lo, hi) = model
    a, b = err[0], err[4]
    ans = {
        k: float(np.dot([1, 1e6 * a, 1e6 * b][: len(v)], v)) for k, v in beta.items()
    }
    ans["ratio"] = None if abs(b) < 1e-4 else 40 + 80 * (a / b - lo) / (hi - lo)
    return ans


if __name__ == "__main__":
    model = fit()
    metrics = {}
    for name, n in [("test", 96), ("transfer", 24)]:
        data = rows(name)
        assert len(data) == n
        for r in data:
            if r["status"] == "completed":
                r["estimates"] = predict(r["err"], model)
        (R / f"{name}_pred15b.json").write_text(json.dumps(data, indent=2))
        for gain in sorted(set(r["gain"] for r in data)):
            sub = [r for r in data if r["gain"] == gain]
            group = dict(n=len(sub), status=Counter(r["status"] for r in sub))
            for k in ["2", "3", "ratio"]:
                errors = []
                hit = 0
                for r in sub:
                    a = r.get("estimates", {}).get(k)
                    if a is not None:
                        errors.append(abs(a - r["grams"]))
                        hit += int((a > 80) == (r["grams"] > 80))
                group[k] = dict(
                    mae=float(np.mean(errors)) if errors else None,
                    correct=hit,
                    n=len(errors),
                )
            metrics[str(gain)] = group
    (R / "adapt15b.json").write_text(
        json.dumps(dict(model=model, metrics=metrics), indent=2)
    )
    print(metrics)
