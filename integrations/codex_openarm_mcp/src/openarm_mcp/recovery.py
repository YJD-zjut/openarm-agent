"""User-approved reprepare branch. Actual executor stage is never rewritten."""
from .errors import AdapterError


def fresh_view(stage):
    return (stage.get("phase") == "general" and bool(stage.get("stage_token"))
            and stage.get("snapshot_incompatible") is False
            and stage.get("evidence", {}).get("free_view_motion") is True)


def observation_reference(stage):
    # Other sources can carry an object or require explicit near-contact retreat.
    return (not stage.get('snapshot_incompatible') and
            (stage.get('phase') == 'global' or fresh_view(stage)))


def preparation_context(stage,context,snapshot_id):
    phase=stage.get('phase')
    if not fresh_view(stage) and phase not in ('local','approached'):
        raise AdapterError('recovery_stage_not_supported','Repreparation is supported only before closure, with a confirmed free view, local or approached state.')
    if (not stage.get('stage_token') or context.get('stage_token')!=stage['stage_token']
        or context.get('phase')!=phase):
        raise AdapterError('recovery_context_changed','This snapshot lacks a matching current visual task context. Call get_available_skills with this snapshot_id, the current task_goal, and target_assessment for D435 using its exact revision; setting parent_bundle_id alone cannot create visual evidence.')
    assessment=context.get('visual_assessment',{})
    if (assessment.get('camera_name')!='d435' or assessment.get('target_visible') is not True
        or context.get('evidence',{}).get('local_target_visible') is not True):
        raise AdapterError('fresh_local_assessment_required','Assess the target in the current wrist snapshot before preparing another approach.')
    if phase=='local' or fresh_view(stage):return None
    receipt=stage.get('receipt',{})
    if receipt.get('skill')!='approach' or not receipt.get('bundle_id'):
        raise AdapterError('approach_receipt_required','Recovery requires an actual completed approach receipt.')
    return {'kind':'reprepare_after_approach_v1','source_phase':'approached','stage_token':stage['stage_token'],
        'parent_bundle_id':receipt['bundle_id'],'snapshot_id':snapshot_id,
        'local_revision':assessment.get('revision'),'physical_stage_reset':False}


def require_current_recovery(recovery,stage):
    if (recovery.get('kind')!='reprepare_after_approach_v1' or recovery.get('physical_stage_reset') is not False
        or recovery.get('source_phase')!='approached' or stage.get('phase')!='approached'
        or recovery.get('stage_token')!=stage.get('stage_token')
        or recovery.get('parent_bundle_id')!=stage.get('receipt',{}).get('bundle_id')):
        raise ValueError('recovery_receipt_or_reference_changed')


def admission_phase(stage,skill):
    """Scope the approved interrupted-align recovery without forging arrival."""
    if stage.get('phase')=='interrupted':
        if (skill=='visual_align' and stage.get('reference_reconciled') is True
            and stage.get('interrupted_motion',{}).get('skill')=='visual_align'):
            return 'approached'
    return stage.get('phase')
