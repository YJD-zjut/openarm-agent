"""Frozen cross-session memory for isolated R02 experiments.

Only an explicitly reviewed, model-visible body response is currently supported.
The caller owns evidence review, session identity and experimental split assignment.
"""
import hashlib
import json
import math


def freeze(examples):
    """Freeze acquisition examples as canonical bytes for a separate session."""
    rows = list(examples)
    refs = [row["execution_ref"] for row in rows]
    if len(refs) != len(set(refs)):
        raise ValueError("duplicate acquisition execution")
    return json.dumps(sorted(rows, key=lambda row: row["execution_ref"]),
                      sort_keys=True, allow_nan=False).encode()


def body_response_example(record, *, family, conditions, delivered_receipt_ref,
                          review_ref):
    """Project a narrow inference-time example from a reviewed evidence record.

    delivered_receipt_ref must come from separate verification of the actual
    model input. A ledger receipt by itself does not establish delivery.
    """
    receipt = record.get("receipt") or {}
    body = receipt.get("body") or {}
    eef = body.get("eef")
    intent = record["decision"]["intent"]
    if (record["coverage"] != "linked" or record["decision"]["source"] != "self"
            or receipt.get("status") != "motion_completed"
            or intent.get("name") != "move"
            or not review_ref or not family or not conditions
            or not delivered_receipt_ref
            or delivered_receipt_ref != record["evidence_refs"].get("receipt")
            or not isinstance(eef, list) or len(eef) != 3
            or not all(type(x) in (int, float) and math.isfinite(x) for x in eef)):
        raise ValueError("body response is unqualified")
    # Allowlist what crosses the evaluation boundary.
    return {
        "execution_ref": record["execution_ref"],
        "session": record["execution_ref"].rsplit("/", 1)[0],
        "family": family,
        "conditions": conditions,
        "receipt_ref": delivered_receipt_ref,
        "review_ref": review_ref,
        "observed_eef_world_m": eef,
    }


def retrieve(blob, *, expected_sha256, session, family, conditions):
    """Return candidates plus omission reasons, leaving use to the Agent."""
    if hashlib.sha256(blob).hexdigest() != expected_sha256:
        raise ValueError("frozen memory checksum mismatch")
    if not session or not family or not conditions:
        raise ValueError("current context is incomplete")
    candidates, omitted = [], {}
    for row in json.loads(blob):
        ref = row["execution_ref"]
        if row["session"] == session:
            omitted[ref] = "same_session"
        elif row["family"] == family:
            omitted[ref] = "same_layout_family"
        elif row["conditions"] != conditions:
            omitted[ref] = "conditions_unmatched"
        else:
            candidates.append({
                "reference": ref,
                "conditions": row["conditions"],
                "past_observed_eef_world_m": row["observed_eef_world_m"],
            })
    return candidates, omitted
