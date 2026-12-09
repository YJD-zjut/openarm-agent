"""Small result contract for V2 continuous attempts.

This module deliberately does not execute skills or infer physical success.  It
only translates an existing guarded skill receipt into the three decisions the
high-level agent needs when a continuous attempt is later wired in.
"""

from copy import deepcopy


def receipt_summary(receipt):
    """Keep decision evidence once; full worker receipts remain on disk."""
    keys=('skill','bundle_id','status','motion_completed','failure_reason','task_success',
          'object_grasp_confirmed','artifacts','motion_evidence','available_recovery')
    out={k:deepcopy(receipt[k]) for k in keys if k in receipt}
    feedback=receipt.get('execution_feedback')
    if isinstance(feedback,dict):
        out['execution_feedback']={k:deepcopy(feedback[k]) for k in
            ('success','stages','active_stage','error','failure_type','controller_failure',
             'arrival','evidence','moveit_execution','pose6d_started','partial_motion_possible',
             'completed_execution_stages','remaining_execution_stage') if k in feedback}
    return out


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
                'completed_skills': completed, 'skill_receipt': receipt_summary(receipt),
                'decision_reason': 'continue_with_fresh_evidence'}
    if status in ('failed', 'rejected'):
        return {'status': 'needs_agent_decision', 'failed_skill': skill,
                'failure_type': receipt.get('failure_reason') or receipt.get('error') or 'skill_failed',
                'completed_skills': completed,
                'available_recovery': receipt.get('available_recovery', []),
                'skill_receipt': receipt_summary(receipt)}
    return {'status': 'stopped', 'failed_skill': skill,
            'failure_type': receipt.get('failure_reason') or receipt.get('error') or 'execution_state_unknown',
            'completed_skills': completed, 'skill_receipt': receipt_summary(receipt)}
