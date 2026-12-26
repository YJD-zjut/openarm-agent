"""Read-only decision-to-physical-receipt provenance.

The tracer deliberately does not infer task success or model error.  It only
binds a decision, execution request, dispatch, receipt and reported status when
identifiers support the binding. Missing or conflicting links remain explicit.
"""
from __future__ import annotations
from collections import Counter
from typing import Any, Iterable


def _id(event: dict[str, Any], key: str) -> str | None:
    if not isinstance(event, dict):
        return None
    value = event.get(key)
    return value if isinstance(value, str) and value else None


def trace(events: Iterable[dict[str, Any]]) -> dict[str, Any]:
    raw_rows = list(events)
    malformed_event_indices = [i for i, event in enumerate(raw_rows)
                               if not isinstance(event, dict)]
    rows = [event for event in raw_rows if isinstance(event, dict)]
    positions = {id(event): index for index, event in enumerate(rows)}
    time_order_violations: list[dict[str, Any]] = []
    step_order_violations: list[dict[str, Any]] = []
    previous_wall: tuple[int, int] | None = None
    previous_step: tuple[int, int] | None = None
    for index, event in enumerate(rows):
        wall = event.get("wall_ns")
        if isinstance(wall, (int, float)) and not isinstance(wall, bool):
            if previous_wall is not None and wall < previous_wall[1]:
                time_order_violations.append({"previous_index": previous_wall[0], "index": index})
            previous_wall = (index, wall)
        step = event.get("step")
        if isinstance(step, int) and not isinstance(step, bool):
            if previous_step is not None and step < previous_step[1]:
                step_order_violations.append({"previous_index": previous_step[0], "index": index})
            previous_step = (index, step)
    decision_ids = [x for x in (_id(e, "id") for e in rows if e.get("kind") == "decision") if x]
    decisions = set(decision_ids)
    decision_id_counts = Counter(decision_ids)
    execution_ids = [x for x in (_id(e, "id") for e in rows if e.get("kind") == "execution") if x]
    executions = set(execution_ids)
    execution_id_counts = Counter(execution_ids)
    by_decision: dict[str, list[dict[str, Any]]] = {}
    for e in rows:
        if e.get("kind") != "execution":
            continue
        d = _id(e, "decision")
        if d:
            by_decision.setdefault(d, []).append(e)
    by_execution: dict[str, list[dict[str, Any]]] = {}
    for e in rows:
        if e.get("kind") == "dispatch":
            key = _id(e, "execution")
            if key:
                by_execution.setdefault(key, []).append(e)
    by_call: dict[str, list[dict[str, Any]]] = {}
    for e in rows:
        if e.get("kind") == "receipt":
            key = _id(e, "call_id")
            if key:
                by_call.setdefault(key, []).append(e)

    records = []
    for d in [e for e in rows if e.get("kind") == "decision"]:
        did = _id(d, "id")
        intent = d.get("intent")
        if not isinstance(intent, dict):
            intent = {}
        call_id = _id(intent, "call_id")
        candidates = by_decision.get(did or "", [])
        problems: list[str] = []
        if not did:
            problems.append("decision_missing_id")
        elif decision_id_counts.get(did, 0) != 1:
            problems.append("decision_duplicate_id")
        if len(candidates) != 1:
            problems.append("execution_missing_or_duplicate")
        candidate_ids = [_id(candidate, "id") for candidate in candidates]
        if any(candidate_ids.count(candidate_id) > 1 for candidate_id in candidate_ids if candidate_id):
            problems.append("execution_duplicate_id")
        execution = candidates[0] if len(candidates) == 1 else None
        xid = _id(execution or {}, "id")
        if xid and execution_id_counts.get(xid, 0) != 1:
            problems.append("execution_duplicate_id")
        dispatches = by_execution.get(xid or "", [])
        if len(dispatches) != 1:
            problems.append("dispatch_missing_or_duplicate")
        receipt_rows = by_call.get(call_id or "", [])
        if len(receipt_rows) != 1:
            problems.append("receipt_missing_or_duplicate")
        receipt = receipt_rows[0] if len(receipt_rows) == 1 else None
        reported_execution = _id((receipt or {}).get("result") or {}, "execution")
        if receipt and xid and reported_execution != xid:
            problems.append("receipt_execution_mismatch")
        if execution is not None and positions.get(id(d), -1) > positions.get(id(execution), -1):
            problems.append("execution_before_decision")
        if execution is not None and dispatches:
            if positions.get(id(execution), -1) > positions.get(id(dispatches[0]), -1):
                problems.append("dispatch_before_execution")
        if dispatches and receipt_rows:
            if positions.get(id(receipt_rows[0]), -1) < positions.get(id(dispatches[0]), -1):
                problems.append("receipt_before_dispatch")
        result = (receipt or {}).get("result") or {}
        status = result.get("status") if isinstance(result, dict) else None
        receipt_results = [r.get("result") for r in receipt_rows if isinstance(r, dict)]
        unknown = any(
            isinstance(item, dict) and
            (item.get("status") == "unknown" or item.get("unknown") is True)
            for item in receipt_results
        )
        records.append({
            "decision_id": did, "call_id": call_id, "execution_id": xid,
            "decision_name": intent.get("name"),
            "dispatch_count": len(dispatches), "receipt_count": len(receipt_rows),
            "status": status, "unknown": bool(unknown),
            "provenance": "bound" if not problems else "unbound",
            "problems": problems,
        })

    referenced = {r["execution_id"] for r in records if r["execution_id"]}
    orphan_execution = sorted(executions - referenced)
    orphan_dispatch = sorted(set(by_execution) - referenced)
    orphan_receipt = sorted({r for rows_ in by_call.values()
                             for row in rows_
                             for r in [_id((row.get("result") or {}), "execution")]
                             if isinstance(row, dict) and r and r not in referenced})
    return {
        "records": records,
        "counts": dict(Counter(r["provenance"] for r in records)),
        "malformed_event_count": len(malformed_event_indices),
        "malformed_event_indices": malformed_event_indices,
        "time_order_violations": time_order_violations,
        "step_order_violations": step_order_violations,
        "unknown_execution_ids": [r["execution_id"] for r in records if r["unknown"]],
        "orphan_execution_ids": orphan_execution,
        "duplicate_execution_ids": sorted(k for k, n in execution_id_counts.items() if n > 1),
        "orphan_dispatch_execution_ids": orphan_dispatch,
        "orphan_receipt_execution_ids": orphan_receipt,
        "claims": {
            "physical_receipt_is_not_task_success": True,
            "unknown_is_not_model_failure": True,
            "unbound_is_not_repaired": True,
        },
    }
