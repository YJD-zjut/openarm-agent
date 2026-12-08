"""Read current stage and existing visual evidence without certifying readiness."""


def review_transition(next_skill, receipt, store, stage_evidence, preparation):
    if not isinstance(receipt, dict) or receipt.get('status') != 'succeeded':
        return {'auto': False, 'reason': 'previous_stage_not_succeeded'}
    post = receipt.get('post_motion_observation') or {}
    if post.get('valid') is False or not post.get('snapshot_id'):
        return {'auto': False, 'reason': 'fresh_post_motion_state_required'}
    snapshot = store.get(post['snapshot_id'])
    stage = stage_evidence.current(snapshot)
    expected = {'visual_align': 'approached', 'grasp': 'aligned', 'lift': 'closed'}
    current_receipt = stage.get('receipt') or {}
    if (stage.get('phase') != expected.get(next_skill)
            or current_receipt.get('bundle_id') != receipt.get('bundle_id')):
        return {'auto': False, 'reason': 'current_stage_receipt_mismatch',
                'stage': stage}
    # The existing review explicitly does not certify correspondence or target
    # stationarity. Its conditional jaw geometry cannot supply a visual verdict.
    review = preparation.review(snapshot, {
        'target_still_applicable': None,
        'reason': 'Review the new post-motion dual-camera evidence before continuing.',
    })
    return {'auto': False, 'reason': 'current_visual_assessment_required',
            'snapshot_id': snapshot['snapshot_id'], 'stage': stage,
            'review': review,
            'closure_geometry_review': (snapshot.get('decision_evidence') or {}).get('closure_geometry_review'),
            'next_skill': next_skill}
