"""Independent check of the archived D30 factor table.

The factor table is a developer diagnostic.  This verifier checks status and
reported geometric fields only.  It does not convert a lift into a successful
hold or infer a causal effect of either factor.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path


REQUIRED = ("D29", "D30-z", "D30-xy", "D30-both")


def audit(path: Path):
    data = json.loads(path.read_text(encoding="utf-8"))
    missing = [key for key in REQUIRED if key not in data]
    if missing:
        raise ValueError(f"missing factor rows: {missing}")
    return {
        "rows": {
            key: {
                "steps": data[key]["steps"],
                "endpoint_mm": data[key]["endpoint_mm"],
                "last_status": data[key]["last_status"],
                "strict_tail": data[key]["strict_tail"],
                "min_tail_mm": data[key]["min_tail_mm"],
                "first": data[key]["first"],
            }
            for key in REQUIRED
        },
        "status_checks": {
            "d29_interrupted": data["D29"]["last_status"] == "interrupted",
            "z_positive_control": data["D30-z"]["strict_tail"] is True,
            "both_positive_control": data["D30-both"]["strict_tail"] is True,
            "xy_unknown_preserved": data["D30-xy"]["last_status"] == "unknown",
        },
    }


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("usage: d30_factor.py <factor.json>")
    print(json.dumps(audit(Path(sys.argv[1])), indent=2, sort_keys=True))
