"""Learner consumes only target features and experience on labeled standards."""
from math import exp

ACTIONS = ("reuse", "reread", "cal", "both", "abstain")
TASKS = ("class", "10", "5")


def sense(errors):
    if abs(errors[4]) < 1e-4:
        return None
    return errors[0] / errors[4], abs(errors[4]) * 1e6


def predict(x, refs):
    lo, hi = refs
    if lo is None or hi is None or hi - lo < 0.05:
        return None
    return 40 + 80 * (x - lo) / (hi - lo)


def reward(y, m, task):
    if y is None:
        return 0
    ok = ((y > 80) == (m > 80)) if task == "class" else abs(y - m) <= int(task)
    return 1 if ok else -1


def act(a, obs, base, read, ref):
    if a == "abstain":
        return None
    fine = a in ("reread", "both")
    x = read() if fine else obs[0]
    anchors = ref(fine) if a in ("cal", "both") else base
    return predict(x, anchors)


def features(obs):
    return [obs[1] / 200.0, float(obs[0] == round(obs[0]))]


def choose(name, obs, task, history):
    if name in ACTIONS:
        return name, {}
    if name == "rule":
        return ("both" if task != "class" and abs(obs[1] - 880) > 200 else "reread"), {}
    if not history:
        return "reuse", {}
    x = features(obs)
    distances = [sum((a - b) ** 2 for a, b in zip(x, r["x"])) for r in history]
    if name == "memory":
        nearest = min(range(len(history)), key=distances.__getitem__)
        return history[nearest]["best"][task], dict(read=[history[nearest]["id"]])
    assert name == "learn"
    weights = [exp(-0.5 * (d - min(distances))) for d in distances]
    values = {
        a: sum(w * r["values"][task][a] for r, w in zip(history, weights))
        / sum(weights)
        for a in ACTIONS
    }
    return max(values, key=values.get), dict(
        read=[r["id"] for r in history], weights=weights, values=values
    )
