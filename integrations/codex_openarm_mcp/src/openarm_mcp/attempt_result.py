"""Small result contract for V2 continuous attempts.

This module deliberately does not execute skills or infer physical success.  It
only translates an existing guarded skill receipt into the three decisions the
high-level agent needs when a continuous attempt is later wired in.
"""

from copy import deepcopy


def classify(receipt, *, completed_skills=()):
    """Return a stable, compact continuation decision from one skill receipt.

    ``succeeded`` means only that the guarded executor returned success.  Grasp
    and lift still require their existing visual/object evidence before a task
    can be called complete.
    """
    if not isinstance(receipt, dict):
        return {'status': 'stopped', 'failure_type': 'invalid_receipt',
                'completed_skills': list(completed_skills)}
    status = receipt.get('status')
    completed = list(completed_skills)
    skill = receipt.get('skill')
    if status == 'succeeded' and skill and skill not in completed:
        completed.append(skill)
    if status == 'succeeded':
        return {'status': 'completed' if receipt.get('task_success') is True else 'needs_agent_decision',
                'completed_skills': completed, 'skill_receipt': deepcopy(receipt),
                'decision_reason': 'continue_with_fresh_evidence'}
    if status in ('failed', 'rejected'):
        return {'status': 'needs_agent_decision', 'failed_skill': skill,
                'failure_type': receipt.get('failure_reason') or receipt.get('error') or 'skill_failed',
                'completed_skills': completed,
                'available_recovery': receipt.get('available_recovery', []),
                'skill_receipt': deepcopy(receipt)}
    return {'status': 'stopped', 'failed_skill': skill,
            'failure_type': receipt.get('failure_reason') or receipt.get('error') or 'execution_state_unknown',
            'completed_skills': completed, 'skill_receipt': deepcopy(receipt)}
