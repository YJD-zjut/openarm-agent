"""Independent D31-D32 wire/ledger audit.

Counts actual archived model response tool calls and control receipts.  It
does not infer that a returned historical record changed the model decision.
"""
from __future__ import annotations

import gzip
import json
import sys
from pathlib import Path


def audit(root: Path):
    out = {}
    for tag in ("D31", "D32"):
        trial = root / tag
        responses = []
        for path in sorted(trial.glob("*.response"), key=lambda p: int(p.stem)):
            payload = json.loads(path.read_text(encoding="utf-8"))
            message = payload["choices"][0]["message"]
            names = [call.get("function", {}).get("name") for call in message.get("tool_calls", [])]
            responses.append({"id": path.stem, "tools": names})
        tools = [name for row in responses for name in row["tools"]]
        rows = []
        with gzip.open(trial / "a11.jsonl.gz", "rt", encoding="utf-8") as handle:
            rows = [json.loads(line) for line in handle if line.strip()]
        control = [json.loads(line) for line in (trial / "control" / "audit.jsonl").read_text().splitlines()]
        out[tag] = {
            "responses": len(responses),
            "wire_refs": len(list(trial.glob("*.wire.refs"))),
            "tool_calls": len(tools),
            "history_reads": tools.count("past_contact_records"),
            "observes": tools.count("observe"),
            "motions": sum(tools.count(name) for name in ("preview_move", "execute_plan", "move")),
            "gripper_calls": tools.count("gripper"),
            "a11_rows": len(rows),
            "trace_rows": len((trial / "evaluation" / "trace.jsonl").read_text().splitlines()),
            "control_segments": len(control),
            "receipt_statuses": [(item.get("receipt") or {}).get("status") for item in control],
            "a11_errors": [
                {"index": row.get("index"), "error": row.get("error")}
                for row in rows if row.get("error")
            ],
        }
    return out


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("usage: d31_d32.py <r03c_data>")
    print(json.dumps(audit(Path(sys.argv[1])), indent=2, sort_keys=True))
