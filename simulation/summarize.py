"""Run on completed sessions only. Text claims require independent annotation."""
from evaluate import *
import csv
from itertools import chain


def row(f):
    v = evaluate(f)
    e = read(f / "events.json")
    hist = read(f / "history.json")
    calls = e["calls"]
    req = e["requests"]
    u = [r.get("usage") or {} for r in req]
    ops = read(f / "operations.json")
    stages = read(f / "stages.json")
    flags = [
        isinstance(c["result"].get("error"), str)
        or c["result"].get("status") == "stopped"
        for c in calls
    ]
    seen = set()
    duplicates = 0
    for item in hist:
        if item["role"] == "assistant":
            for call in item.get("tool_calls", []):
                args = call["function"]
                key = (args["name"], args["arguments"])
                if key in seen:
                    duplicates += 1
                seen.add(key)
    body = [o["error"] for o in ops if "error" in o]
    obj = next((a for a in v["objects"] if a["color"] == "red"), {})
    return dict(
        case=read(f / "config.json")["case"],
        run=f.name,
        end=e["termination"],
        hold=v["red_lift_hold"],
        place=v["placed"],
        disturb=v["other_disturbance"],
        lift_m=obj.get("lift_m"),
        max_lift_m=obj.get("max_lift_m"),
        hold_samples=obj.get("hold_samples_max"),
        zone_error_m=obj.get("zone_error_m"),
        requests=len(req),
        calls=len(calls),
        errors=sum(bool(i) for i in flags),
        schema_errors=sum(not c["schema"] for c in calls),
        identical_calls=duplicates,
        operations=len(ops),
        partial=sum(o["partial"] for o in ops),
        collision_stop=int((f / "collision.json").exists()),
        searched=len(read(f / "candidates.json")),
        peak_tracking_rad=max(
            (s["peak_joint_tracking_rad"] for s in stages), default=None
        ),
        max_relative_error_m=max((a["distance_m"] for a in body), default=None),
        snapshots=len(e["observations"]),
        prompt=sum(a.get("prompt_tokens", 0) for a in u),
        output=sum(a.get("completion_tokens", 0) for a in u),
        cached=sum(
            a.get("prompt_tokens_details", {}).get("cached_tokens", 0) for a in u
        ),
        reasoning=sum(
            a.get("completion_tokens_details", {}).get("reasoning_tokens", 0) for a in u
        ),
        model_s=sum(r["s"] for r in req),
        tools_s=sum(c["s"] for c in calls),
        search_s=sum(a["elapsed_s"] for a in e["search"]),
        sim_s=e["sim_s"],
        wall_s=e["wall_s"],
    )


if __name__ == "__main__":
    rows = [row(Path(f)) for f in sys.argv[1:]]
    writer = csv.DictWriter(sys.stdout, fieldnames=list(rows[0]))
    writer.writeheader()
    writer.writerows(rows)
