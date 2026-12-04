import numpy as np
from scipy.spatial.transform import Rotation

from src.controllers.leader_follower_mapping import (
    LeaderFollowerMapper,
    mirror_tcp_delta,
    tcp_delta,
    validate_mapped_target,
)


def test_mirror_maps_translation_and_keeps_initial_follower_pose() -> None:
    left_start = np.eye(4)
    left_start[:3, 3] = [0.2, 0.3, 0.4]
    left_now = left_start.copy()
    left_now[:3, 3] += [0.01, 0.02, -0.03]
    right_start = np.eye(4)
    right_start[:3, 3] = [0.5, -0.4, 0.6]

    target = mirror_tcp_delta(left_start, left_now, right_start)

    np.testing.assert_allclose(target[:3, 3], [0.51, -0.42, 0.57])
    np.testing.assert_allclose(target[:3, :3], right_start[:3, :3])


def test_mirror_maps_rotation_to_a_proper_rotation() -> None:
    left_start = np.eye(4)
    left_now = np.eye(4)
    left_now[:3, :3] = Rotation.from_euler("xyz", [0.1, -0.2, 0.3]).as_matrix()

    target = mirror_tcp_delta(left_start, left_now, np.eye(4))

    np.testing.assert_allclose(target[:3, :3].T @ target[:3, :3], np.eye(3), atol=1e-8)
    assert np.isclose(np.linalg.det(target[:3, :3]), 1.0)


def test_measured_tcp_delta_is_spatial() -> None:
    previous = np.eye(4)
    current = np.eye(4)
    current[:3, 3] = [0.001, -0.002, 0.003]
    current[:3, :3] = Rotation.from_rotvec([0.01, 0.02, -0.03]).as_matrix()
    np.testing.assert_allclose(tcp_delta(previous, current), [0.001, -0.002, 0.003, 0.01, 0.02, -0.03])


def test_mapper_requires_baseline_and_tracks_incremental_pose() -> None:
    mapper = LeaderFollowerMapper()
    left_0 = np.eye(4)
    right_0 = np.eye(4)
    right_0[:3, 3] = [0.4, -0.2, 0.5]
    try:
        mapper.target(left_0, right_0)
        raise AssertionError("mapper should require a baseline")
    except RuntimeError:
        pass

    mapper.reset(left_0, right_0)
    left_1 = left_0.copy()
    left_1[:3, 3] = [0.003, 0.004, -0.002]
    target_1 = mapper.target(left_1, right_0)
    np.testing.assert_allclose(target_1[:3, 3], [0.403, -0.204, 0.498])

    right_actual = target_1.copy()
    right_actual[:3, 3] += [0.0005, 0.0, 0.0]
    target_2 = mapper.target(left_1, right_actual)
    np.testing.assert_allclose(target_2[:3, 3], target_1[:3, 3])
    mapper.advance(left_1, right_actual)
    left_2 = left_1.copy()
    left_2[1, 3] += 0.002
    target_3 = mapper.target(left_2, right_actual)
    np.testing.assert_allclose(target_3[:3, 3], [0.4035, -0.206, 0.498])


def test_target_envelope_accepts_safe_target_and_rejects_low_or_far_target() -> None:
    anchor = np.eye(4)
    anchor[2, 3] = 0.4
    target = anchor.copy()
    target[0, 3] += 0.01
    validate_mapped_target(
        target,
        anchor,
        max_translation_m=0.03,
        max_rotation_rad=0.2,
        minimum_z_m=0.1,
    )

    too_far = target.copy()
    too_far[0, 3] = anchor[0, 3] + 0.04
    import pytest

    with pytest.raises(ValueError, match="translation envelope"):
        validate_mapped_target(
            too_far,
            anchor,
            max_translation_m=0.03,
            max_rotation_rad=0.2,
            minimum_z_m=0.1,
        )

    low_anchor = anchor.copy()
    low_anchor[2, 3] = 0.3
    too_low = low_anchor.copy()
    too_low[2, 3] = 0.29
    with pytest.raises(ValueError, match="height floor"):
        validate_mapped_target(
            too_low,
            low_anchor,
            max_translation_m=0.03,
            max_rotation_rad=0.2,
            minimum_z_m=0.32,
        )
