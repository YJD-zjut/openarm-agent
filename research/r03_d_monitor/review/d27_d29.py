"""Independent record-level audit for R03-D D27-D29.

This intentionally avoids model calls and evaluator re-execution.  It reports
what the archived a11, trace, and control ledgers contain, leaving semantic
causes and physical success as separate judgments.
"""
from __future__ import annotations

import gzip
import json
import sys
from pathlib import Path


def read_jsonl(path: Path):
    with path.open(encoding="utf-8") as handle:
        return [json.loads(line) for line in handle if line.strip()]


def read_gzip_jsonl(path: Path):
    with gzip.open(path, "rt", encoding="utf-8") as handle:
        return [json.loads(line) for line in handle if line.strip()]


def audit(root: Path):
    result = {}
    for tag in ("D27", "D28", "D29"):
        trial = root / tag
        a11 = read_gzip_jsonl(trial / "a11.jsonl.gz")
        trace = read_jsonl(trial / "evaluation" / "trace.jsonl")
        control = read_jsonl(trial / "control" / "audit.jsonl")
        errors = [
            {"index": row.get("index"), "error": row.get("error"), "action": row.get("action")}
            for row in a11
            if row.get("error")
        ]
        receipts = [row.get("receipt", {}) for row in control]
        result[tag] = {
            "a11_rows": len(a11),
            "trace_rows": len(trace),
            "control_segments": len(control),
            "first_error": errors[0] if errors else None,
            "error_count": len(errors),
            "final_receipt": receipts[-1] if receipts else None,
            "terminal_rows": sum(bool(row.get("terminal")) for row in a11),
            "response_files": len(list(trial.glob("*.response"))),
            "wire_refs": len(list(trial.glob("*.wire.refs"))),
        }
    return result


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("usage: d27_d29.py <r03c_data>")
    print(json.dumps(audit(Path(sys.argv[1])), indent=2, sort_keys=True))
