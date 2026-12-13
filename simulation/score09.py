"""Post-run, target-specific truth. Ignore legacy red-only summary keys."""
from evaluate import read, Path, evaluate, np, json
from summarize import row
import csv, sys


def score(f, target):
    cfg = read(f / "config.json")
    w = read(f / "window.json")
    objects = evaluate(f)["objects"]
    (t,) = [x for x in objects if x["color"] == target]
    disturb = any(x["excursion_m"] > 0.005 for x in objects if x != t)
    follow = w["interrupted"] is None and w["T2"]["t"] - w["T1"]["t"] >= 1.199
    ops = read(f / "operations.json")
    placed = (
        t["placed"]
        and not disturb
        and follow
        and all(x["status"] == "completed" for x in ops)
    )
    pred = f / "prediction.jsonl"
    signals = (
        [json.loads(s) for s in pred.read_text().splitlines()] if pred.exists() else []
    )
    signal = [s for s in signals if s["kind"] == "innovation"]
    stages = read(f / "stages.json")
    r = dict(
        case=cfg.get("case"),
        run=f.name,
        target=target,
        physical=placed,
        disturbance=disturb,
        follow=follow,
        hold=t["hold_samples_max"],
        zone_mm=1000 * t["zone_error_m"] if t["zone_error_m"] is not None else None,
        stable=t["stable_support"],
        retreat=t["retreat"],
        operations=len(ops),
        stops=[x.get("reason") for x in ops if x["status"] != "completed"],
        inspect=sum(x["label"] == "inspect" for x in stages),
        innovation=[round(x["error"], 3) for x in signal],
        monitor=[x["event"] for x in signal],
    )
    if (f / "events.json").exists():
        e = read(f / "events.json")
        h = read(f / "history.json")[-1]
        a = row(f)
        r.update(
            {
                k: a[k]
                for k in "end requests calls errors schema_errors prompt cached output reasoning model_s tools_s search_s sim_s wall_s".split()
            }
        )
        r.update(
            fresh=bool(
                ops and any(x["after_operation"] == len(ops) for x in e["observations"])
            ),
            answer=h.get("content")
            if h["role"] == "assistant" and not h.get("tool_calls")
            else None,
        )
    return r


def save(rows):
    w = csv.DictWriter(sys.stdout, fieldnames=list(rows[0]))
    w.writeheader()
    w.writerows(rows)


if __name__ == "__main__":
    # Independent task manifest, never indexed by the agent.
    colors = ["red", "blue", "green", "yellow", "blue", "green"]
    results = []
    for p in sorted(Path("runs/desktop09").glob("*/run.json")):
        f = Path("runs") / read(p)["run"]
        if not (f / "physics.npz").exists():
            continue
        i = int(p.parent.name.split("-")[-1])
        r = score(f, colors[i])
        if i == 5:
            r["physical"] = None
        results.append(r)
    save(results)
