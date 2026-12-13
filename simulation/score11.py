"""Independent offline audit. Run after workers have stopped."""
import json, sys
from pathlib import Path
from score10 import score, read


def audit(f):
    e = read(f / "events.json")
    calls = e["calls"]
    history = read(f / "history.json")
    last = history[-1]
    r = dict(
        run=f.name,
        termination=e["termination"],
        requests=len(e["requests"]),
        calls=len(calls),
        wall=e["wall_s"],
        sim=e["sim_s"],
        model_s=sum(t["s"] for t in e["requests"]),
        tool_s=sum(c["s"] for c in calls),
        report=last.get("content") if last["role"] == "assistant" else None,
    )
    usage = [t["usage"] for t in e["requests"] if t.get("usage") is not None]
    r["missing_usage"] = len(e["requests"]) - len(usage)
    for field in ["prompt_tokens", "completion_tokens"]:
        r[field] = sum(u[field] for u in usage)
    r["cached"] = sum(u["prompt_tokens_details"]["cached_tokens"] for u in usage)
    r["reasoning"] = sum(
        u["completion_tokens_details"]["reasoning_tokens"] for u in usage
    )
    r["errors"] = [
        c["result"].get("error") or c["result"].get("reason")
        for c in calls
        if c["result"].get("error") or c["result"].get("reason")
    ]
    if (f / "evaluation/trace.jsonl").exists():
        trace = [
            json.loads(x)
            for x in (f / "evaluation/trace.jsonl").read_text().splitlines()
        ]
        first = next((t["step"] for t in trace if t["success"]), None)
        placed = [
            i
            for i, c in enumerate(calls)
            if c["tool"] == "place_on_support"
            and c["result"].get("status") == "motion_completed"
        ]
        r.update(
            steps=len(trace),
            first=first,
            final=trace[-1]["success"],
            withdraw=bool(placed),
            post_snapshot=bool(
                placed
                and any(
                    c["tool"] == "get_robot_snapshot" for c in calls[placed[-1] + 1 :]
                )
            ),
        )
    else:
        r["openarm"] = score(f)
    return r


if __name__ == "__main__":
    for root in sys.argv[1:]:
        for p in sorted(Path("runs", root).glob("*/run.json")):
            print(
                json.dumps(
                    dict(
                        group=root,
                        key=p.parent.name,
                        **audit(Path("runs") / read(p)["run"])
                    ),
                    ensure_ascii=False,
                )
            )
