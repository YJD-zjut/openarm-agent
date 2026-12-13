"""Read only after stopping simulation. This module is never imported by policies."""
from pathlib import Path
import json, sys
from score11 import audit, read

root = Path("runs")


def readlines(p):
    return [json.loads(l) for l in p.read_text().splitlines()]


def rows():
    seen = set()
    for group in ("engine13", "resume13", "evidence13"):
        for path in sorted((root / group).glob("*/run.json")):
            key = path.parent.name
            assert key not in seen
            seen.add(key)
            d = root / read(path)["run"]
            if not (d / "events.json").exists():
                yield dict(key=key, group=group, run=d.name, incomplete=True)
                continue
            r = audit(d)
            events = read(d / "events.json")
            trace = readlines(d / "evaluation/trace.jsonl")
            hits = [t["step"] for t in trace if t["step"] > 10 and t["success"]]
            calls = events["calls"]
            receipts = [(c["tool"], c["result"]) for c in calls]
            r.update(
                key=key,
                group=group,
                setup_s=events["setup_s"],
                any_hit=bool(hits),
                retained=r["withdraw"] and r["final"],
                sampled=sum(t.get("advanced_steps", 0) for n, t in receipts),
                operations=[
                    [n, t["reason"]]
                    for n, t in receipts
                    if "reason" in t and "operation_number" in t
                ],
                previews=[len(t["options"]) for n, t in receipts if "options" in t],
            )
            yield r


def servo():
    for file in ("servo13", "restore13", "pd13", "reuse13"):
        for r in readlines(root / (file + ".jsonl")):
            log = read(root / r["run"] / "servo.json")
            assert len(log) == r["steps"]
            r.update(
                series=file,
                mae_mm=sum(l.get("error", 0) * 1000 for l in log) / len(log)
                if log and "error" in log[0]
                else None,
            )
            yield r


if __name__ == "__main__":
    for row in servo() if "servo" in sys.argv else rows():
        print(json.dumps(row, ensure_ascii=False))
