"""Validate an EASG proposal and produce a pose goal without executing it."""

import numpy as np
from scipy.spatial.transform import Rotation


def preview_easg_action(proposal, observation, *, now_ns, max_age_ns, max_step_m):
    """Use trusted local observation fields, never geometry supplied by the model."""
    skill = proposal.get('next_skill')
    if skill == 'observe':
        return {'status': 'observe', 'goal': None, 'reasons': []}
    if skill != 'approach':
        return {'status': 'blocked', 'goal': None, 'reasons': ['unsupported_skill']}

    reasons = []
    if observation.get('extrinsic_status') != 'verified_current_mount':
        reasons.append('extrinsic_unverified')
    if observation.get('usable_for_action') is not True:
        reasons.append('grounding_unusable')
    if (observation.get('approach_path_observed') is not True
            or observation.get('approach_path_clear') is not True):
        reasons.append('approach_clearance_unconfirmed')
    stamp = observation.get('received_unix_ns')
    if type(stamp) is not int or not 0 <= now_ns - stamp <= max_age_ns:
        reasons.append('observation_missing_or_stale')
    if (not observation.get('revision')
            or proposal.get('expected_revision') != observation['revision']):
        reasons.append('observation_revision_mismatch')
    if reasons:
        return {'status': 'blocked', 'goal': None, 'reasons': reasons}

    try:
        delta = np.asarray(proposal.get('delta_tcp_m'), dtype=float)
        pose = np.asarray(observation.get('T_base_tcp'), dtype=float)
        covered = np.asarray(observation.get('clearance_checked_delta_tcp_m'), dtype=float)
        distance_mm = float(observation.get('target_plane_distance_mm'))
    except (TypeError, ValueError):
        return {'status': 'blocked', 'goal': None, 'reasons': ['invalid_action_geometry']}
    if (delta.shape != (3,) or not np.isfinite(delta).all()
            or not 0 < np.linalg.norm(delta) <= max_step_m
            or not np.isfinite(distance_mm) or not 0 < delta[2] < distance_mm / 1000):
        return {'status': 'blocked', 'goal': None, 'reasons': ['invalid_approach_increment']}
    if covered.shape != (3,) or not np.array_equal(covered, delta):
        return {'status': 'blocked', 'goal': None, 'reasons': ['clearance_for_different_increment']}
    if (pose.shape != (4, 4) or not np.isfinite(pose).all()
            or not np.allclose(pose[3], [0, 0, 0, 1])
            or not np.allclose(pose[:3, :3].T @ pose[:3, :3], np.eye(3), atol=1e-6)
            or not np.isclose(np.linalg.det(pose[:3, :3]), 1., atol=1e-6)
            or observation.get('base_frame') != 'openarm_body_link0'):
        return {'status': 'blocked', 'goal': None, 'reasons': ['invalid_current_tcp_pose']}
    rotation = pose[:3, :3]
    return {'status': 'goal_preview', 'reasons': [], 'goal': {
        'frame': observation['base_frame'],
        'position_m': (pose[:3, 3] + rotation @ delta).tolist(),
        'orientation_xyzw': Rotation.from_matrix(rotation).as_quat().tolist(),
    }}
