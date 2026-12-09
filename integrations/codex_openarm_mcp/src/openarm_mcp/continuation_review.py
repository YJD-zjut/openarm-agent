"""Review current receipts and geometry for existing candidate-carry preparation."""
import math


def execution_evidence(receipt):
    """Both actual MCP receipt shape and original executor result shape."""
    feedback=receipt.get('execution_feedback') or receipt.get('attempt_decision',{}).get('skill_receipt',{}).get('execution_feedback')
    return (feedback or receipt).get('evidence',{})


def closure_pose_unchanged(snapshot,reference):
    """Use the approved 0.01 rad measured trajectory-start bound, not stationarity."""
    try:
        for camera in ('d415','d435'):
            before=reference['frame_metadata'][camera]['components']['joint_state']
            after=snapshot['frames'][camera]['components']['joint_state']
            old=dict(zip(before['name'],before['position']));new=dict(zip(after['name'],after['position']))
            for j in range(1,8):
                name=f'openarm_right_joint{j}'
                if not math.isfinite(old[name]) or not math.isfinite(new[name]) or abs(new[name]-old[name])>=.01:return False
        return True
    except (KeyError,TypeError):return False


def target_assessment(snapshot, receipt, *, contact_candidate=False):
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
    row = (report.get('camera_evidence') or report.get('decision_summary') or {}).get('d415') or {}
    surface = row.get('visible_red_surface') or row.get('red_surface') or {}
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
        if contact_candidate:
            # Closure may occlude edges and introduce red/depth outliers. The
            # median must still occupy the selected volume, with a real contact
            # receipt and unchanged arm pose since admitted closure. This only
            # supports a verification lift, not proof of object attachment.
            if execution_evidence(receipt).get('outcome',{}).get('state')!='contact_candidate' or not closure_pose_unchanged(snapshot,reference):return None
            supported=all(bounds[0][axis]<=points[1][axis]<=bounds[1][axis] for axis in range(3))
        else:
            supported=all(bounds[0][axis] <= points[0][axis] <= points[1][axis]
                         <= points[2][axis] <= bounds[1][axis] for axis in range(3))
        if not supported:
            return None
    except (TypeError, ValueError):
        return None
    return {'revisions': revisions, 'target_still_applicable': True,
            'reason': ('Actual contact-candidate closure receipt, arm pose within the original startup bound since admitted closure, and current fixed-camera median red-depth point in the selected target volume. Supports only candidate verification lift, not grasp confirmation.' if contact_candidate else
            'Confirmed stage receipt and paired current FK/gripper; fixed-camera red-depth 5/50/95 percentiles lie within the selected original target volume in current TCP coordinates. This supports existing preparation, not independent object-pose verification.')}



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
    if assessment is None and next_skill=='lift':
        assessment=target_assessment(snapshot,receipt,contact_candidate=True)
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
            if execution_evidence(receipt).get('outcome', {}).get('state') != 'contact_candidate':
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
