"""Offline one-step Panda response from commanded OSC and legal end effector feedback."""
from pathlib import Path
import json, numpy as np, time, sys


def samples(f):
    # Archive reader discards reward and privileged state before producing any features.
    commands = np.array(
        [
            json.loads(l)["u"][:3]
            for l in (f / "evaluation/trace.jsonl").read_text().splitlines()
        ]
    )
    prev = 0
    rows = []
    for p in sorted(f.glob("*.npz"), key=lambda p: int(p.stem)):
        with np.load(p) as data:
            h = data["history"]
            end = int(data["steps"])
            if len(h) and end > prev:
                n = end - prev
                assert len(h) in (n, n + 1)
                pos = np.vstack([h[:n, :3], data["eef"]])
                y = np.diff(pos, axis=0)
                u = commands[prev:end]
                lag = np.vstack([np.zeros(3), y[:-1]])
                rows.extend(np.hstack([u, lag, y]))
            prev = end
    return np.asarray(rows).reshape(-1, 9)


def fit(x):
    models = {}
    for k in (3, 6):
        a = x[:, :k].copy()
        if k == 6:
            a[:, 3:] *= 100
        models[str(k)] = np.linalg.solve(a.T @ a + 1e-6 * np.eye(k), a.T @ x[:, 6:])
    return models


def main():
    load = lambda p: Path("runs") / json.loads(p.read_text())["run"]
    train = []
    models = {}
    for key in ("p3", "p4"):
        train.extend(samples(load(Path("runs/fused11") / key / "run.json")))
        start = time.perf_counter()
        models[key] = fit(np.array(train))
        print(
            json.dumps(
                dict(
                    stage=key,
                    steps=len(train),
                    fit_s=time.perf_counter() - start,
                    models={k: v.tolist() for k, v in models[key].items()},
                )
            )
        )
    for group in ["frozen12", "recover12"]:
        for p in sorted(Path("runs", group).glob("*/run.json")):
            x = samples(load(p))
            if not len(x):
                continue
            t = time.perf_counter()
            y = x[:, 6:]
            preds = {"still": np.zeros_like(y), "persistence": x[:, 3:6]}
            for key, m in models.items():
                preds[key + "linear"] = x[:, :3] @ m["3"]
                preds[key + "lag"] = np.hstack([x[:, :3], 100 * x[:, 3:6]]) @ m["6"]
            elapsed = time.perf_counter() - t
            print(
                json.dumps(
                    dict(
                        case=p.parent.name,
                        n=len(x),
                        batch_s=elapsed,
                        mm={
                            k: float(np.mean(np.linalg.norm(y - v, axis=1)) * 1000)
                            for k, v in preds.items()
                        },
                    )
                )
            )


if __name__ == "__main__":
    main()
