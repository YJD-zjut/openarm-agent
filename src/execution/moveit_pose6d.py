"""One approved pose: trajectory, feedback-bound 6D correction, new observation.
Hardware operations are injected; importing this module performs no I/O.
"""
import hashlib, json
from pathlib import Path
import numpy as np


def pose_matrix(value):
    t = np.asarray(value, dtype=float)
    if (t.shape != (4, 4) or not np.isfinite(t).all()
            or not np.allclose(t[3], [0, 0, 0, 1])
            or not np.allclose(t[:3, :3].T @ t[:3, :3], np.eye(3), atol=1e-6)
            or not np.isclose(np.linalg.det(t[:3, :3]), 1, atol=1e-6)):
        raise ValueError('invalid_goal_pose')
    return t


def assert_no_incident(directory):
    for parent in [Path(directory).resolve(), *Path(directory).resolve().parents]:
        if (parent / 'collision_incident.json').exists():
            raise RuntimeError('collision_latched: old target cannot be resumed')


def run_chain(hooks, goal, output, request_id, registry=None):
    """No retry, rollback motion, descent, closure or lift; failures latch result."""
    goal = pose_matrix(goal).copy()
    output = Path(output)
    if not isinstance(request_id, str) or not request_id.strip():
        raise ValueError('request_id_required')
    assert_no_incident(output)
    output.mkdir(parents=True, exist_ok=True)
    registry = Path(registry) if registry else output.parent / '.moveit_pose6d_requests'
    registry.mkdir(parents=True, exist_ok=True)
    with (registry / (hashlib.sha256(request_id.encode()).hexdigest() + '.json')).open('x') as f:
        json.dump({'request_id': request_id, 'output': str(output.resolve())}, f)
    with (output / 'execution_claim.json').open('x') as f:
        json.dump({'request_id': request_id, 'goal_tcp_matrix': goal.tolist(),
                   'scope': 'trajectory_then_pose6d_same_goal', 'automatic_retry': False}, f)
    result = {'request_id': request_id, 'success': False, 'stages': [],
              'gripper_commands': 0, 'automatic_retry': False}
    def stage(name, operation):
        assert_no_incident(output)
        result['active_stage'] = name
        value = operation()
        result['stages'].append(name)
        return value
    try:
        stage('preflight', hooks.preflight)
        executed = stage('moveit', hooks.moveit)
        if executed.get('success') is not True or executed.get('moveit_error_code') != 1:
            raise RuntimeError('moveit_execution_failed_or_unknown')
        # This hook checks fresh feedback before any controller handoff.
        result['moveit_execution']={k:executed[k] for k in ('success','action_status','moveit_error_code','arm_goal_submitted') if k in executed}
        result['partial_motion_possible']=True
        feedback=stage('post_moveit_feedback', hooks.feedback)
        result['post_moveit_feedback']={k:feedback[k] for k in ('revision','joint_state') if isinstance(feedback,dict) and k in feedback}
        result['retained_reference_handoff']=stage('retained_reference_handoff', hooks.handoff)
        correction = stage('prepare_pose6d', lambda: hooks.prepare(goal.copy()))
        if not np.array_equal(pose_matrix(correction['goal_tcp_matrix']), goal):
            raise RuntimeError('correction_goal_changed')
        result['pose6d_started']=True
        corrected = stage('pose6d', hooks.correct)
        if corrected.get('completed') is not True or corrected.get('guard_fault') is not None:
            raise RuntimeError('pose6d_failed_or_unknown')
        observed = stage('new_observation', hooks.observe)
        if observed.get('fresh_after_correction') is not True:
            raise RuntimeError('post_correction_observation_not_fresh')
        assessed = stage('arrival_check', lambda: hooks.assess(goal.copy(), observed))
        if assessed.get('arrived') is not True:
            raise RuntimeError('actual_goal_not_reached')
        result.update(success=True, arrival=assessed, next_skill='observe_local',
                      observation_revision=observed.get('revision'))
    except Exception as error:
        result.update(error=str(error), next_skill='stop', requires_review=True)
    finally:
        (output / 'result.json').write_text(json.dumps(result, indent=2))
    return result
