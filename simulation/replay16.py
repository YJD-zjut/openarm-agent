"""Separate replay environment, history builder and evaluator."""
import json, random, sys
from pathlib import Path
from collections import Counter, defaultdict
from statistics import mean
from policy16 import *

R = Path("runs")


def rows(f):
    return list(map(json.loads, (R / f).read_text().splitlines()))


def good(r):
    return r["status"] == "completed" and sense(r["err"]) is not None


def reference(bank, r):
    byseed = defaultdict(dict)
    for v in bank:
        if (
            v["gain"] == r["gain"]
            and v["width"] == r["width"]
            and v["seed"] != r["seed"]
        ):
            byseed[v["seed"]][v["grams"]] = v
    used = []
    for s in sorted(byseed):
        pair = [byseed[s][m] for m in [40, 120]]
        used.extend(x["run"] for x in pair)
        if all(map(good, pair)):
            return used, [sense(x["err"])[0] for x in pair]
    return used, [None, None]


def decision(r, base, bank, degrade, task, name, hist):
    x, z = sense(r["err"])
    fmt = lambda a: round(a) if a is not None and degrade else a
    obs = fmt(x), z
    a, why = choose(name, obs, task, hist)
    ids = []

    def ref(fine):
        used, measure = reference(bank, r)
        ids.extend(used)
        return measure if fine else list(map(fmt, measure))

    y = act(a, obs, base, lambda: x, ref)
    return dict(obs=obs, action=a, refs=ids, estimate=y, why=why)


def train():
    dev = rows("load15bdev.jsonl")
    base = [
        mean(sense(r["err"])[0] for r in dev if r["gain"] == 3 and r["grams"] == m)
        for m in [40, 120]
    ]
    bank = rows("load15btest.jsonl")
    cases = list(filter(good, bank))
    random.Random(16001).shuffle(cases)
    return base, append([], cases, base, bank)


def append(history, cases, base, bank):
    for r in cases:
        for coarse in [False, True]:
            probes = {
                a: decision(r, base, bank, coarse, "class", a, []) for a in ACTIONS
            }
            v = {
                t: {
                    a: reward(d["estimate"], r["grams"], t) - 0.1 * len(d["refs"])
                    for a, d in probes.items()
                }
                for t in TASKS
            }
            history.append(
                dict(
                    id=len(history),
                    run=r["run"],
                    standard=r["grams"],
                    x=features(probes["reuse"]["obs"]),
                    values=v,
                    best={t: max(v[t], key=v[t].get) for t in TASKS},
                    probes=probes,
                )
            )
    return history


def main():
    base, h = train()
    bank = rows("rig16_0.jsonl") + rows("rig16_1.jsonl")
    assert len(bank) == 64 and len({r["run"] for r in bank}) == 64
    refs = [r for r in bank if r["seed"] < 1610]
    test = [r for r in bank if r["seed"] >= 1610]
    assert len(test) == 48 and not {x["run"] for x in bank} & {x["run"] for x in h}
    ids = {r["run"]: r for r in bank}
    policies = {k: [] for k in ["reuse", "reread", "cal", "both", "rule"]}
    policies.update(memory=h, learn=h, early=h[:16])
    evaluate(test, refs, base, h, policies, "esl16")


def evaluate(test, refs, base, h, policies, folder):
    ids = {r["run"]: r for r in test}
    assert not set(ids) & (
        {r["run"] for r in refs}
        | {x["run"] for x in h}
        | {ref for x in h for p in x["probes"].values() for ref in p["refs"]}
    )
    decisions = []
    for r in test:
        if not good(r):
            continue
        for coarse in [False, True]:
            for t in TASKS:
                for name, hist in policies.items():
                    d = decision(
                        r,
                        base,
                        refs,
                        coarse,
                        t,
                        "learn"
                        if name in ("early", "updated", "recent")
                        else "memory"
                        if name == "memory_new"
                        else name,
                        hist,
                    )
                    decisions.append(
                        dict(
                            run=r["run"],
                            channel="round" if coarse else "native",
                            task=t,
                            policy=name,
                            **d
                        )
                    )
    dest = R / folder
    dest.mkdir()

    def save(path, x):
        (dest / path).write_text(json.dumps(x))

    save("history.json", dict(base=base, writes=h))
    save("decisions.json", decisions)
    # Outcome labels enter only here.
    stats = defaultdict(Counter)
    first = {}
    for d in decisions:
        r = ids[d["run"]]
        t = d["task"]
        val = reward(d["estimate"], r["grams"], t)
        k = (r["run"], d["channel"], t)
        n = len(d["refs"])
        if d["policy"] == "reuse":
            first[k] = val
        for scope in ["all", d["channel"], "g" + str(r["gain"])]:
            c = stats["/".join((scope, t, d["policy"]))]
            c.update(["n", d["action"], {0: "unknown", 1: "hit", -1: "miss"}[val]])
            c["ref_lifts"] += n
            c["utility"] += val - 0.1 * n
            c["fixed"] += int(first[k] == -1 and val == 1)
            c["broke"] += int(first[k] == 1 and val == -1)
    save("scores.json", stats)
    for s in [refs, test]:
        print(Counter(r["status"] for r in s))
    for key, v in stats.items():
        if key.startswith("all/"):
            print(
                key,
                *[
                    round(v[k], 2)
                    for k in [
                        "n",
                        "hit",
                        "miss",
                        "unknown",
                        "ref_lifts",
                        "utility",
                        "fixed",
                        "broke",
                    ]
                ]
            )


if __name__ == "__main__":
    main()
