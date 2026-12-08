"""Review current receipts and geometry for existing candidate-carry preparation."""
import math


def target_assessment(snapshot, receipt):
    """Conservative occupancy check using existing baseline red-depth summaries.

    This supports only a planning hypothesis after actual closure. It does not
    certify stationarity, contact force, hidden faces or physical grasp success.
    No fit, tolerance, collision exception or motion target is created here.
    """
    report = snapshot.get('decision_evidence') or {}
    reference = report.get('reference') or {}
    if (reference.get('bundle_id') != receipt.get('bundle_id')
            or reference.get('source') != 'recorded_current_task_observation'
            or reference.get('replay') is not False
            or reference.get('geometry', {}).get('target_id') != 'red_cube'):
        return None
    revisions = {}
    for camera in ('d415', 'd435'):
        frame = snapshot.get('frames', {}).get(camera) or {}
        robot = frame.get('robot_evidence') or {}
        if (frame.get('source') != 'robot_bridge' or frame.get('valid') is not True
                or not frame.get('revision') or not robot.get('tcp_pose')
                or not robot.get('gripper') or robot.get('errors')):
            return None
        revisions[camera] = frame['revision']
    # Use the fixed camera for occupancy, since closure can occlude the wrist.
    row = report.get('camera_evidence', {}).get('d415') or {}
    surface = row.get('visible_red_surface') or {}
    relation = reference.get('conditional_current_tcp_relations', {}).get('d415') or {}
    bounds = relation.get('target_bounds_tcp_m_if_object_unchanged')
    points = surface.get('tcp_xyz_percentiles_m')
    if (row.get('valid') is not True or row.get('revision') != revisions['d415']
            or relation.get('paired_revision') != revisions['d415']
            or surface.get('touches_image_border') is not False
            or not bounds or not points):
        return None
    try:
        if len(bounds) != 2 or len(points) != 3 or any(len(p) != 3 for p in bounds + points):
            return None
        if not all(math.isfinite(v) for p in bounds + points for v in p):
            return None
        if not all(bounds[0][axis] <= points[0][axis] <= points[1][axis]
                   <= points[2][axis] <= bounds[1][axis] for axis in range(3)):
            return None
    except (TypeError, ValueError):
        return None
    return {'revisions': revisions, 'target_still_applicable': True,
            'reason': 'Confirmed stage receipt and paired current FK/gripper; fixed-camera red-depth 5/50/95 percentiles lie within the selected original target volume in current TCP coordinates. This is a conservative target-volume consistency check for existing preparation, not an independent full-object pose measurement. Historical transforms and predicted hidden geometry retain their original uncertainty.'}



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
    assessment = target_assessment(snapshot, receipt)
    report = snapshot.get('decision_evidence') or {}
    if assessment is not None:
        if next_skill == 'grasp':
            jaws = report.get('closure_geometry_review') or {}
            rows = jaws.get('camera_evidence') or {}
            # Existing nominal pad/target comparisons, with measured slide/FK.
            # Hidden pad remains model-predicted, never observed contact.
            comparisons = [row.get('target_comparison_if_unchanged') for row in rows.values()
                           if row.get('two_finger_model_available') is True]
            if not comparisons or not all(
                    comparison is not None
                    and comparison.get('negative_side_clearance_mm', -1) >= 0
                    and comparison.get('positive_side_clearance_mm', -1) >= 0
                    and len(comparison.get('pad_xz_interval_overlaps_m', [])) == 2
                    and all(pad.get('x_overlap', -1) > 0 and pad.get('z_overlap', -1) > 0
                            for pad in comparison['pad_xz_interval_overlaps_m'])
                    for comparison in comparisons):
                assessment = None
            else:
                assessment.update(grasp_ready=True, two_jaw_geometry_verified=True, concrete_blockers=[])
        if next_skill == 'lift':
            if receipt.get('evidence', {}).get('outcome', {}).get('state') != 'contact_candidate':
                assessment = None
            else:
                assessment.update(grasp_confirmed=False, candidate_carry_supported=True)
        if assessment is not None:
            return {'auto': True, 'reason': 'current_depth_and_stage_geometry_support_preparation',
                    'snapshot_id': snapshot['snapshot_id'], 'assessment': assessment,
                    'stage_token': stage.get('stage_token'), 'parent_bundle_id': current_receipt['bundle_id'],
                    'next_skill': next_skill}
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
