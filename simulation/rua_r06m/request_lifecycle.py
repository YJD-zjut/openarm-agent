"""Read-only lifecycle audit for persisted inference request journals.

The audit never retries or cancels a request.  It reports what is recorded and
keeps missing terminal events as ``pending_or_unknown`` while a run may still
be active.
"""

from __future__ import annotations

from collections import defaultdict
from pathlib import Path
from typing import Any
import json


LIFECYCLE_EVENTS = {"post_intent", "accepted", "transport_response", "unresolved"}


def _identities(item: dict[str, Any]) -> list[dict[str, Any]]:
    """Return identity records from the journal's supported event layouts."""
    found: list[dict[str, Any]] = []
    for key in ("endpoint", "identity"):
        value = item.get(key)
        if isinstance(value, dict):
            found.append(value)
    worker_event = item.get("worker_event")
    if isinstance(worker_event, dict) and isinstance(worker_event.get("identity"), dict):
        found.append(worker_event["identity"])
    return found


def audit(paths: list[str | Path], expected_run: str | None = None) -> dict[str, Any]:
    records: dict[str, list[dict[str, Any]]] = defaultdict(list)
    malformed: list[dict[str, Any]] = []
    for raw_path in paths:
        path = Path(raw_path)
        for line_no, line in enumerate(path.read_text().splitlines(), 1):
            if not line.strip():
                continue
            try:
                item = json.loads(line)
                request_id = item["request_id"]
                event = item["event"]
                if event not in LIFECYCLE_EVENTS | {"sample"} or not isinstance(request_id, str) or not request_id:
                    raise ValueError("unsupported event or request id")
            except (ValueError, KeyError, TypeError, json.JSONDecodeError) as exc:
                malformed.append({"path": str(path), "line": line_no, "error": str(exc)})
                continue
            records[request_id].append(item)

    rows: list[dict[str, Any]] = []
    for request_id, events in sorted(records.items()):
        by_event: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for item in events:
            by_event[item["event"]].append(item)
        runs = {
            identity.get("run_id")
            for item in events for identity in _identities(item)
            if identity.get("run_id") is not None
        }
        runs.update(item.get("run_id") for item in events if item.get("run_id") is not None)
        identity_values: dict[str, set[str]] = defaultdict(set)
        request_identity_mismatch = False
        for item in events:
            for identity in _identities(item):
                if identity.get("request_id") is not None and identity["request_id"] != request_id:
                    request_identity_mismatch = True
                for key, value in identity.items():
                    identity_values[key].add(json.dumps(value, sort_keys=True, separators=(",", ":")))
        issues: list[str] = []
        if len(by_event["post_intent"]) != 1:
            issues.append("post_intent_count")
        if len(by_event["accepted"]) != 1:
            issues.append("accepted_count")
        if len(by_event["accepted"]) > 1:
            issues.append("accepted_duplicate")
        terminal_count = len(by_event["transport_response"]) + len(by_event["unresolved"])
        if terminal_count > 1:
            issues.append("terminal_event_duplicate_or_conflict")
        if len(runs) != 1 or (expected_run is not None and runs != {expected_run}):
            issues.append("run_identity_mismatch")
        if any(len(values) > 1 for values in identity_values.values()):
            issues.append("endpoint_identity_mismatch")
        if request_identity_mismatch:
            issues.append("request_identity_mismatch")

        core = [item["event"] for item in events if item["event"] in LIFECYCLE_EVENTS]
        positions = {name: [i for i, event in enumerate(core) if event == name] for name in LIFECYCLE_EVENTS}
        intent_positions = positions["post_intent"]
        accepted_positions = positions["accepted"]
        terminal_positions = positions["transport_response"] + positions["unresolved"]
        if len(intent_positions) == 1 and len(accepted_positions) == 1:
            if intent_positions[0] > accepted_positions[0]:
                issues.append("lifecycle_order")
            if terminal_positions and terminal_positions[0] < intent_positions[0]:
                issues.append("lifecycle_order")
            if terminal_positions and terminal_positions[0] < accepted_positions[0]:
                issues.append("lifecycle_order")
        elif len(intent_positions) == 1 and terminal_positions and terminal_positions[0] < intent_positions[0]:
            issues.append("lifecycle_order")
        clocks = [item.get("monotonic_ns") for item in events]
        clocks = [value for value in clocks if isinstance(value, (int, float))]
        if any(later < earlier for earlier, later in zip(clocks, clocks[1:])):
            issues.append("event_clock_order")
        if any(item.get("automatic_resubmission") is True for item in by_event["unresolved"]):
            issues.append("automatic_resubmission_recorded")

        terminal = len(by_event["transport_response"]) == 1 and len(by_event["unresolved"]) == 0
        unresolved = len(by_event["unresolved"]) == 1 and len(by_event["transport_response"]) == 0
        waiting_for_acceptance = (
            terminal_count == 0
            and len(by_event["post_intent"]) == 1
            and len(by_event["accepted"]) == 0
            and issues == ["accepted_count"]
        )
        status = "completed" if terminal and not issues else (
            "unknown" if unresolved and not issues else
            "pending_or_unknown" if not terminal_count and (not issues or waiting_for_acceptance) else
            "anomalous"
        )
        sample_events = by_event["sample"]
        phases = [
            item.get("worker_event", {}).get("phase")
            for item in sample_events
            if isinstance(item.get("worker_event"), dict)
            and isinstance(item.get("worker_event", {}).get("phase"), str)
        ]
        rows.append({
            "request_id": request_id,
            "events": {key: len(value) for key, value in sorted(by_event.items())},
            "status": status,
            "terminal_event": "transport_response" if terminal else "unresolved" if unresolved else None,
            "issues": issues,
            "sample_count": len(sample_events),
            "latest_phase": phases[-1] if phases else None,
        })

    return {
        "requests": rows,
        "summary": {
            "total": len(rows),
            "completed": sum(row["status"] == "completed" for row in rows),
            "unknown": sum(row["status"] == "unknown" for row in rows),
            "pending_or_unknown": sum(row["status"] == "pending_or_unknown" for row in rows),
            "anomalous": sum(row["status"] == "anomalous" for row in rows),
            "malformed_lines": len(malformed),
        },
        "malformed": malformed,
        "scope": "Persisted journal events only. Missing response is not classified as failure while the run is active.",
    }


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("journal", nargs="+", type=Path)
    parser.add_argument("--run", dest="run")
    parser.add_argument("--summary-only", action="store_true")
    args = parser.parse_args()
    result = audit(args.journal, args.run)
    if args.summary_only:
        result.pop("requests", None)
        result.pop("malformed", None)
    print(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True))
