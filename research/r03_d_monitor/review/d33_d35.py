"""Independent D33-D35 ledger audit, without model calls or replay."""
from __future__ import annotations

import gzip
import json
import sys
from pathlib import Path


def audit(root: Path):
    result = {}
    for tag in ("D33", "D34", "D35"):
        trial = root / tag
        with gzip.open(trial / "a11.jsonl.gz", "rt", encoding="utf-8") as handle:
            a11 = [json.loads(line) for line in handle if line.strip()]
        trace = (trial / "evaluation" / "trace.jsonl").read_text(encoding="utf-8").splitlines()
        control = [json.loads(line) for line in (trial / "control" / "audit.jsonl").read_text().splitlines()]
        errors = [
            {"index": row.get("index"), "error": row.get("error"), "action": row.get("action")}
            for row in a11 if row.get("error")
        ]
        result[tag] = {
            "a11_rows": len(a11),
            "trace_rows": len(trace),
            "control_segments": len(control),
            "responses": len(list(trial.glob("*.response"))),
            "wire_refs": len(list(trial.glob("*.wire.refs"))),
            "first_error": errors[0] if errors else None,
            "error_count": len(errors),
            "receipt_statuses": [(item.get("receipt") or {}).get("status") for item in control],
            "final_receipt": control[-1].get("receipt") if control else None,
        }
    return result


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("usage: d33_d35.py <r03c_data>")
    print(json.dumps(audit(Path(sys.argv[1])), indent=2, sort_keys=True))
