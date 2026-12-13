"""Produce machine-readable totals with paired denominators and failures."""
from audit13 import *
from collections import Counter


def summarize(group):
    return dict(
        n=len(group),
        **{
            k: round(sum(x[k] for x in group), 4)
            for k in (
                "final",
                "retained",
                "any_hit",
                "steps",
                "sampled",
                "requests",
                "calls",
                "prompt_tokens",
                "missing_usage",
                "cached",
                "completion_tokens",
                "reasoning",
                "model_s",
                "wall",
                "setup_s",
                "sim",
                "tool_s",
            )
        },
        stops=Counter(x["termination"] for x in group),
        issues=Counter(y for x in group for y in x["errors"])
    )


def export(out):
    out.mkdir(exist_ok=True)
    a = list(rows())
    b = list(servo())
    for name, arr in [("trials", a), ("control", b)]:
        (out / (name + ".jsonl")).write_text(
            "".join(json.dumps(x, ensure_ascii=False) + "\n" for x in arr)
        )
    full = [r for r in a if not r.get("incomplete")]
    dev = [r for r in full if r["group"] == "evidence13"]
    base = {r["key"]: r for r in full if r["group"] != "evidence13"}
    prev = {x["key"]: x for x in readlines(Path("../../v12/release/trials.jsonl"))}
    pairs = {
        key: [old["final"], base[key]["final"] if key in base else None]
        for key, old in prev.items()
    }
    hist = [v for k, v in base.items() if k in prev]
    new = [v for k, v in base.items() if k not in prev]
    data = dict(
        pairs=pairs,
        historical=summarize(hist),
        heldout=summarize(new),
        development=summarize(dev),
        control={},
    )
    for series, mode in sorted(set((r["series"], r["mode"]) for r in b)):
        g = [r for r in b if r["series"] == series and r["mode"] == mode]
        data["control"][series + "_" + mode] = dict(
            n=len(g),
            passed=[r["case"] for r in g if not r["error"]],
            steps=sum(r["steps"] for r in g),
            changed=sum(r["changed"] for r in g),
            accepted=[r["case"] for r in g if r.get("accepted")],
            mm=round(sum(r["mm"] for r in g) / len(g), 3),
            wall=round(sum(r["wall"] for r in g), 3),
        )
    (out / "metrics.json").write_text(json.dumps(data, indent=2, ensure_ascii=False))
    return data


if __name__ == "__main__":
    print(json.dumps(export(Path(sys.argv[1]))))
