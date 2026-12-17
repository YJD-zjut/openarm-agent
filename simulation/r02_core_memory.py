"""Frozen cross-session memory for isolated R02 experiments.

Only an explicitly reviewed, model-visible body response is currently supported.
The caller owns evidence review, session identity and experimental split assignment.
"""
import hashlib
import json
import math
from dataclasses import dataclass


def _canonical(value):
    return json.dumps(value, sort_keys=True, allow_nan=False).encode()


def freeze(examples, *, review_manifest, expected_review_sha256):
    """Freeze acquisition examples matched to a separately pinned review manifest."""
    if hashlib.sha256(review_manifest).hexdigest() != expected_review_sha256:
        raise ValueError("review manifest checksum mismatch")
    reviews = json.loads(review_manifest)
    by_ref = {row["review_ref"]: row for row in reviews}
    if len(by_ref) != len(reviews):
        raise ValueError("duplicate review reference")
    rows = list(examples)
    refs = [row["execution_ref"] for row in rows]
    if len(refs) != len(set(refs)):
        raise ValueError("duplicate acquisition execution")
    approved = []
    for row in rows:
        review = by_ref.get(row["review_ref"])
        candidate_sha = hashlib.sha256(_canonical(row)).hexdigest()
        if (not review or review.get("disposition") != "eligible"
                or review.get("candidate_sha256") != candidate_sha):
            raise ValueError("candidate has no matching eligible review")
        if "approved_views" in row:
            raise ValueError("candidate cannot assign its own exposure scope")
        views = review.get("approved_views", ["residual"])
        if not isinstance(views, list) or views not in (["residual"], ["residual", "raw_feedback"]):
            raise ValueError("unsupported review exposure scope")
        # Preserve bytes for originally frozen residual-only experiments.
        approved.append({**row, "approved_views": views} if "raw_feedback" in views else row)
    return _canonical({
        "review_manifest_sha256": expected_review_sha256,
        "examples": sorted(approved, key=lambda row: row["execution_ref"]),
    })


@dataclass(frozen=True)
class Conditions:
    """Pre-action context supplied from the live representation."""
    body: str
    controller: str
    action_frame: str


def body_response_example(record, *, family, conditions, feedback_wire, review_ref):
    """Project a reviewed endpoint residual that appeared in an accepted request."""
    receipt = record.get("receipt") or {}
    local = record["effects"].get("local") or {}
    if not local or any(receipt.get(name) != value for name, value in local.items()):
        raise ValueError("receipt conflicts with the local execution effect")
    residual = receipt.get("target_minus_actual_world_m")
    intent = record["decision"]["intent"]
    if (record["coverage"] != "linked" or record["decision"]["source"] != "self"
            or receipt.get("status") != "motion_completed"
            or intent.get("name") != "move"
            or not review_ref or not family
            or intent.get("args", {}).get("frame") != conditions.action_frame
            or not isinstance(residual, list) or len(residual) != 3
            or not all(type(x) in (int, float) and math.isfinite(x) for x in residual)):
        raise ValueError("body response is unqualified")
    digest = hashlib.sha256(feedback_wire).hexdigest()
    if digest not in record["accepted_feedback_wires"]:
        raise ValueError("feedback request has no accepted ledger binding")
    messages = json.loads(feedback_wire)["messages"]
    visible = [
        json.loads(message["content"]) for message in messages
        if message.get("role") == "tool" and message.get("tool_call_id") == intent["call_id"]
    ]
    allowed = [receipt]
    if "resolved" in receipt:
        allowed.append({
            **receipt,
            "original_move": intent["args"],
            "resolved_frame": "world point m, orientation xyzw",
        })
    if len(visible) != 1 or visible[0] not in allowed:
        raise ValueError("receipt is absent, incomplete or ambiguous in request")
    return {
        "execution_ref": record["execution_ref"],
        "session": record["execution_ref"].rsplit("/", 1)[0],
        "family": family,
        "conditions": vars(conditions),
        "receipt_ref": record["evidence_refs"]["receipt"],
        "feedback_wire_sha256": digest,
        "review_ref": review_ref,
        "observed_residual_world_m": residual,
        "visible_feedback": visible[0],
    }


def retrieve(blob, *, expected_sha256, session, family, conditions, raw_feedback=False):
    """Return candidates plus omission reasons, leaving use to the Agent."""
    if hashlib.sha256(blob).hexdigest() != expected_sha256:
        raise ValueError("frozen memory checksum mismatch")
    if not session or not family or not conditions:
        raise ValueError("current context is incomplete")
    candidates, omitted = [], {}
    for row in json.loads(blob)["examples"]:
        ref = row["execution_ref"]
        if row["session"] == session:
            omitted[ref] = "same_session"
        elif row["family"] == family:
            omitted[ref] = "same_layout_family"
        elif row["conditions"] != vars(conditions):
            omitted[ref] = "conditions_unmatched"
        elif raw_feedback and "raw_feedback" not in row.get("approved_views", []):
            omitted[ref] = "raw_feedback_unreviewed"
        else:
            candidate = {"reference": ref, "conditions": row["conditions"]}
            if raw_feedback:
                candidate["past_tool_feedback"] = row["visible_feedback"]
            else:
                candidate["past_target_minus_actual_world_m"] = row["observed_residual_world_m"]
            candidates.append(candidate)
    return candidates, omitted
