"""Minimal orchestration for the V2 grasp attempt.

The callbacks are adapters around the existing preparation and guarded
execution workers.  This module owns no robot policy, coordinates, or motion;
it only prevents the high-level caller from having to dispatch deterministic
stage transitions one at a time.
"""

from time import monotonic

from .attempt_result import classify


STAGES = ("approach", "visual_align", "grasp", "lift")


def run_attempt(*, start_bundle, prepare, execute, assess, completed_skills=()):
    """Run admitted stages until a decision or stop is required.

    ``prepare(skill, parent_bundle, context)`` returns a new bundle id or a
    dict containing ``status='needs_agent_decision'``. ``execute`` returns the
    unchanged guarded worker receipt. ``assess`` receives the fresh receipt and
    must return ``{'auto': True}`` only for an evidence-supported deterministic
    transition. No retry is performed here.
    """
    parent = start_bundle
    completed = list(completed_skills)
    receipts = []
    timings = []
    start = monotonic()
    for skill in STAGES:
        if skill == "approach" and parent != start_bundle:
            continue
        if skill != "approach":
            gate = assess(skill, receipts[-1] if receipts else None)
            if not isinstance(gate, dict) or gate.get("auto") is not True:
                return {"status": "needs_agent_decision", "failed_skill": skill,
                        "failure_type": (gate or {}).get("reason", "evidence_review_required"),
                        "completed_skills": completed, "receipts": receipts,
                        "elapsed_s": monotonic() - start}
        stage_start = monotonic()
        bundle = parent if skill == "approach" else prepare(skill, parent, receipts[-1])
        if not isinstance(bundle, str):
            result = bundle if isinstance(bundle, dict) else {"status": "stopped", "failure_type": "invalid_preparation"}
            result.setdefault("completed_skills", completed)
            result.setdefault("receipts", receipts)
            result.setdefault("elapsed_s", monotonic() - start)
            return result
        receipt = execute(skill, bundle)
        receipts.append(receipt)
        timings.append({"skill": skill, "elapsed_s": monotonic() - stage_start})
        decision = classify(receipt, completed_skills=completed)
        completed = decision["completed_skills"]
        if decision["status"] == "stopped":
            decision.update(receipts=receipts, timings=timings, elapsed_s=monotonic() - start)
            return decision
        parent = bundle
    return {"status": "needs_agent_decision", "completed_skills": completed,
            "receipts": receipts, "timings": timings,
            "decision_reason": "visual_verification_required",
            "elapsed_s": monotonic() - start}
