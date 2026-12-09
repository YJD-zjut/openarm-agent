"""Minimal orchestration for the V2 grasp attempt.

The callbacks are adapters around the existing preparation and guarded
execution workers.  This module owns no robot policy, coordinates, or motion;
it only prevents the high-level caller from having to dispatch deterministic
stage transitions one at a time.
"""

from time import monotonic,time_ns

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
    automatic_transitions = []
    start = monotonic()
    if completed != list(STAGES[:len(completed)]):
        return {"status": "stopped", "failure_type": "nonconsecutive_completed_stages", "completed_skills": completed}
    remaining = STAGES[len(completed):]
    for index, skill in enumerate(remaining):
        if index > 0:
            gate = assess(skill, receipts[-1] if receipts else None)
            if not isinstance(gate, dict) or gate.get("auto") is not True:
                return {"status": "needs_agent_decision", "failed_skill": skill,
                        "failure_type": gate.get("reason", "evidence_review_required") if isinstance(gate, dict) else "evidence_review_required",
                        "completed_skills": completed, "receipts": receipts,
                        "transition_review": gate, "timings": timings, "automatic_transitions": automatic_transitions,
                        "elapsed_s": monotonic() - start}
        stage_start = monotonic()
        bundle = parent if index == 0 else prepare(skill, parent, receipts[-1] if receipts else None)
        if not isinstance(bundle, str):
            result = bundle if isinstance(bundle, dict) else {"status": "stopped", "failure_type": "invalid_preparation"}
            result.setdefault("completed_skills", completed)
            result.setdefault("receipts", receipts)
            result.setdefault("timings", timings)
            result.setdefault("automatic_transitions", automatic_transitions)
            result.setdefault("elapsed_s", monotonic() - start)
            return result
        preparation_seconds = monotonic() - stage_start
        execution_start = monotonic()
        execute_start_ns=time_ns()
        receipt = execute(skill, bundle)
        receipts.append(receipt)
        timings.append({"skill": skill, "elapsed_s": monotonic() - stage_start,
                        "preparation_s": preparation_seconds, "execution_s": monotonic() - execution_start})
        timings[-1].update(execute_started_unix_ns=execute_start_ns,receipt_returned_unix_ns=time_ns())
        decision = classify(receipt, completed_skills=completed)
        completed = decision["completed_skills"]
        if receipt.get('status') != 'succeeded':
            decision.update(receipts=receipts, timings=timings, automatic_transitions=automatic_transitions, elapsed_s=monotonic() - start)
            return decision
        if index > 0:
            automatic_transitions.append({'from':remaining[index-1], 'to':skill, 'reason':gate.get('reason')})
        parent = bundle
    return {"status": "needs_agent_decision", "completed_skills": completed,
            "receipts": receipts, "timings": timings, "automatic_transitions": automatic_transitions,
            "decision_reason": "visual_verification_required",
            "elapsed_s": monotonic() - start}
