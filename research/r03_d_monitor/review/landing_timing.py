"""Independent consistency checks for the D33-D35 landing timing table."""
from __future__ import annotations

import json
import sys
from pathlib import Path


EXPECTED = {
    "D33": {"landing_steps": 9, "first_support": [9, 6], "samples_after_support": 19, "stop": "unknown"},
    "D34": {"landing_steps": 9, "first_support": [9, 7], "samples_after_support": 18, "stop": "unknown"},
    "D35": {"landing_steps": 19, "first_support": [19, 12], "samples_after_support": 13, "stop": None},
}


def audit(path: Path):
    table = json.loads(path.read_text(encoding="utf-8"))
    result = {}
    for tag, expected in EXPECTED.items():
        row = table[tag]
        checks = {
            "landing_step": row["landing_steps"] == expected["landing_steps"],
            "support_sample": row["first_support"] == expected["first_support"],
            "post_support_samples": row["samples_after_support"] == expected["samples_after_support"],
            "stop_status": row["score"].get("stop") == expected["stop"],
        }
        result[tag] = {"checks": checks, "all_match": all(checks.values()),
                       "onset_dz_mps": row["onset_dz_mps"], "score": row["score"]}
    return result


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("usage: landing_timing.py <landing.json>")
    print(json.dumps(audit(Path(sys.argv[1])), indent=2, sort_keys=True))
