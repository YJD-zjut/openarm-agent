"""End-of-study verifier analysis. Never invoked by an acting policy."""
import json
from pathlib import Path
from collections import defaultdict, Counter
import numpy as np

root = Path("runs")


def lines(name):
    return [json.loads(x) for x in (root / name).read_text().splitlines()]


def main():
    raw = lines("verify14/log.jsonl")
    labels = lines("cross14/model/log.jsonl")
    assert len(raw) == 144
    actual = {(r["scene"], r["choice"]): r["lift"] for r in lines("effects14.jsonl")}
    assert len(actual) == 16 and all(len(v) == 1 for v in actual.values())
    identity = {
        (r["scene"], r["target"], r["arm"]): r for r in labels if r["scene"] < 8
    }
    motion = {(r["scene"], r["choice"]): r for r in raw if not r["target"]}
    results = defaultdict(Counter)
    rows = []
    for r in raw:
        i, c, t = r["scene"], r["choice"], r["target"]
        if not t:
            continue
        y = t in actual[i, c]
        arm = ("near" if r["near"] else "far") + ("_prior" if r["prior"] else "_clean")

        def add(name, a, items):
            category = (
                ("hit" if y else "false_accept")
                if a == "Y"
                else ("false_reject" if y else "reject")
                if a == "N"
                else "unknown"
                if a == "U"
                else "invalid"
            )
            results[name][category] += 1
            results[name]["requests"] += len(items)
            results[name]["wall"] += sum(x["wall"] for x in items)
            results[name]["tokens"] += sum(x["usage"]["total_tokens"] for x in items)
            rows.append(
                dict(i=i, c=c, t=t, truth=y, arm=name, answer=a, result=category)
            )

        add(arm, r["pred"], [r])
        if arm == "far_clean":
            for key in ("initial", "blind", "carry", "solo", "dialog"):
                what = identity[i, t, key]
                which = motion[i, c]
                a, b = what["pred"], which["pred"]
                ans = (
                    ("Y" if a == b else "N")
                    if a in ("L", "R") and b in ("L", "R")
                    else "U"
                )
                items = [what, which]
                if key in ("dialog", "carry"):
                    items.append(identity[i, t, "initial"])
                add("join_" + key, ans, items)
    agg = dict(
        motion_correct=sum(r["pred"] == c for (i, c), r in motion.items()),
        verification=results,
    )
    for mode in results:
        assert sum(x["arm"] == mode for x in rows) == 32
    choices = json.loads((root / "reuse14.json").read_text())["rows"]
    y = defaultdict(Counter)
    for a in choices:
        for i, c in enumerate(a["choices"]):
            y[a["mode"]][
                "abstain"
                if c == "U"
                else "target"
                if a["target"] in actual[i, c]
                else "other"
            ] += 1
    agg["branch_lookup"] = y
    agg["api"] = {}
    for name in ["decisions14", "cross14/model", "verify14"]:
        x = lines(name + "/log.jsonl")
        agg["api"][name] = dict(
            n=len(x),
            seconds=sum(a["wall"] for a in x),
            tokens=sum(a["usage"]["total_tokens"] for a in x),
            cached=sum(a["usage"]["prompt_tokens_details"]["cached_tokens"] for a in x),
        )
    (root / "verify14/score.json").write_text(json.dumps(agg, indent=2))
    (root / "verify14/pairs.json").write_text(json.dumps(rows, indent=2))
    print(json.dumps(agg))


if __name__ == "__main__":
    main()
