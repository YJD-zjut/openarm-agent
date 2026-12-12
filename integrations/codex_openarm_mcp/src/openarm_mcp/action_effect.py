"""Independent evidence analysis. No dispatch, command correction or verdict thresholds."""
import numpy as np
from scipy.spatial.transform import Rotation
from scene.manager import transform


def delta(start, end, frame):
    """Express measured translation and SO(3) change in the requested axes."""
    a,b = transform(start),transform(end)
    r = a[:3,:3]
    d = b[:3,3]-a[:3,3]
    if frame=='base':
        change = b[:3,:3] @ r.T
    elif frame=='tcp':
        d = r.T @ d
        change = r.T @ b[:3,:3]
    else:
        raise ValueError('unsupported_frame')
    return dict(frame=frame,translation_m=d.tolist(),
                rotation_vector_rad=Rotation.from_matrix(change).as_rotvec().tolist())


def residual(expected, observed):
    if expected['frame']!=observed['frame']:
        raise ValueError('frame_mismatch')
    def vectors(row):
        data = np.asarray([row['translation_m'],row['rotation_vector_rad']],float)
        if data.shape!=(2,3) or not np.isfinite(data).all():
            raise ValueError('invalid_vectors')
        return data[0],Rotation.from_rotvec(data[1])
    x,a = vectors(expected)
    y,b = vectors(observed)
    return dict(distance_m=float(np.linalg.norm(y-x)),angle_rad=float((a.inv()*b).magnitude()))


def analyze(bundle, request, result, goal=None, *, intent=None, effect=None):
    if not bundle or result.get('bundle_id')!=bundle or result.get('action',request['action'])!=request['action']:
        raise ValueError('receipt_identity_mismatch')
    report = dict(bundle_id=bundle, status=result['status'],motion_attempted=result.get('motion_attempted'),
                  action=request['action'],independent_intent=intent,independent_effect=effect,
                  actual=None,task_success=None)
    evidence = (result.get('execution_feedback') or {}).get('evidence') or {}
    report.update(failure=result.get('failure_type') or evidence.get('error'),
                  partial_motion_possible=evidence.get('partial_motion_possible'),
                  completed_stages=evidence.get('completed_execution_stages'),
                  motion_completed=result.get('motion_completed'))
    if request['action']=='gripper':
        report.update(nominal=request['gripper_command'],reported_outcome=result.get('gripper_outcome'))
        for side in ('before','after'):
            state = (result.get('actual_'+side) or {}).get('full_joint_state') or {}
            report[side+'_slides_m'] = {n:x for n,x in zip(state.get('name',[]),state.get('position',[]),strict=True)
                                      if n.startswith('openarm_right_finger_joint')}
        return report
    if request['action']!='move_relative':
        raise ValueError('unsupported_action')
    nominal = {k:request[k] for k in ('frame','translation_m','rotation_vector_rad')}
    report.update(nominal=nominal, reference_to_feedback=None)
    if intent is not None:
        report['intent_to_nominal'] = residual(intent,nominal)
    if goal is None:
        report['missing']='recorded_goal'
        return report
    if goal['relative_intent']!=request:
        raise ValueError('request_goal_mismatch')
    start = goal['actual_reference_tcp']
    frame = request['frame']
    planned = delta(start,goal['goal_tcp'],frame)
    report['nominal_to_goal'] = residual(nominal,planned)
    if result.get('actual_tcp') is None:
        report['missing']='actual_tcp'
        return report
    if (result['relative_reference']['tcp']!=start or result['goal_tcp']!=goal['goal_tcp']
            or result['actual_tcp']!=result['actual_after']['T_base_tcp']):
        raise ValueError('pose_evidence_mismatch')
    # Separate planner-reference vs encoder sample skew from measured FK motion.
    before = result['actual_before']['T_base_tcp']
    final = result['actual_tcp']
    report.update(actual=delta(before,final,frame),actual_source='passive encoder FK',
                  reference_to_feedback=delta(start,final,frame),
                  reference_to_before=delta(start,before,frame),
                  goal_to_feedback=residual(planned,delta(start,final,frame)))
    return report
