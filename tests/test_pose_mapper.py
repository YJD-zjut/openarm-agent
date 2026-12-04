import numpy as np
from scipy.spatial.transform import Rotation

from src.teleop.pose_mapper import PoseMapper


def _mapper(**kwargs):
    return PoseMapper(
        np.eye(3),
        {"normal": 1.0, "fine": 0.5},
        0.0,
        rotation_scales={"normal": 1.0, "fine": 0.5},
        orientation_enabled=True,
        **kwargs,
    )


def test_orientation_uses_leader_local_axes_not_base_axes():
    mapper = _mapper()
    leader_start = np.eye(4)
    leader_start[:3, :3] = Rotation.from_euler("z", 1.0).as_matrix()
    follower_start = np.eye(4)
    follower_start[:3, :3] = Rotation.from_euler("y", -0.7).as_matrix()
    mapper.begin(leader_start, follower_start)

    leader_now = leader_start.copy()
    leader_now[:3, :3] = leader_start[:3, :3] @ Rotation.from_euler("x", 0.25).as_matrix()
    target = mapper.target(leader_now)
    expected = follower_start[:3, :3] @ Rotation.from_euler("x", 0.25).as_matrix()
    np.testing.assert_allclose(target[:3, :3], expected, atol=1e-8)


def test_orientation_axis_sign_and_lock_are_explicit():
    mapper = _mapper(orientation_axis_signs=(1.0, -1.0, 1.0), orientation_axes=(True, False, True))
    leader_start = np.eye(4)
    follower_start = np.eye(4)
    mapper.begin(leader_start, follower_start)
    leader_now = leader_start.copy()
    leader_now[:3, :3] = Rotation.from_rotvec([0.2, 0.4, 0.3]).as_matrix()
    target = mapper.target(leader_now)
    expected = Rotation.from_rotvec([0.2, 0.0, 0.3]).as_matrix()
    np.testing.assert_allclose(target[:3, :3], expected, atol=1e-8)
