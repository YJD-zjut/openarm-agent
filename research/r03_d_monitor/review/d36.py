"""Independent D36 ledger audit. No model calls or simulation replay."""
from __future__ import annotations

import gzip
import json
import sys
from pathlib import Path


def audit(trial: Path):
    rows = [json.loads(line) for line in gzip.open(trial / "a11.jsonl.gz", "rt") if line.strip()]
    trace = (trial / "evaluation" / "trace.jsonl").read_text().splitlines()
    control = [json.loads(line) for line in (trial / "control" / "audit.jsonl").read_text().splitlines()]
    tools = []
    last_response_tools = []
    for path in sorted(trial.glob("*.response"), key=lambda item: int(item.stem)):
        msg = json.loads(path.read_text())["choices"][0]["message"]
        names = [call.get("function", {}).get("name") for call in msg.get("tool_calls", [])]
        tools.extend(names)
        last_response_tools = names
    return {
        "a11_rows": len(rows),
        "trace_rows": len(trace),
        "control_segments": len(control),
        "responses": len(list(trial.glob("*.response"))),
        "wire_refs": len(list(trial.glob("*.wire.refs"))),
        "tool_calls": len(tools),
        "history_reads": tools.count("past_contact_records"),
        "observes": tools.count("observe"),
        "preview_moves": tools.count("preview_move"),
        "execute_plans": tools.count("execute_plan"),
        "gripper_calls": tools.count("gripper"),
        "a11_errors": [{"index": row.get("index"), "error": row.get("error")} for row in rows if row.get("error")],
        "receipt_statuses": [(item.get("receipt") or {}).get("status") for item in control],
        "last_response_has_no_tool": bool(list(trial.glob("*.response"))) and not last_response_tools,
    }


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("usage: d36.py <D36 directory>")
    print(json.dumps(audit(Path(sys.argv[1])), indent=2, sort_keys=True))
