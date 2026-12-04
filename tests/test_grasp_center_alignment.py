import numpy as np
import pytest
from scipy.spatial.transform import Rotation

from planning.grasp_center_alignment import (
    compute_grasp_center_alignment,
    desired_tcp_pose_for_grasp,
)


def test_vertical_descent_uses_contact_offset_not_infinite_tool_axis():
    tcp = np.eye(4)
    tcp[:3, :3] = Rotation.from_euler("y", 5.0, degrees=True).as_matrix()
    tcp[:3, 3] = [0.30, -0.15, 0.40]
    block = np.array([0.30, -0.15, 0.025])

    result = compute_grasp_center_alignment(block, tcp, [0, 0, 1], 0.0,
        tcp_to_grasp_center=np.array([0.0, 0.0, 0.02]),
        approach_direction_base=np.array([0.0, 0.0, -1.0]))

    assert result.planar_delta[0] == pytest.approx(-0.02 * np.sin(np.deg2rad(5)))
    higher = tcp.copy()
    higher[2, 3] += 0.1
    other = compute_grasp_center_alignment(block, higher, [0, 0, 1], 0.0,
        tcp_to_grasp_center=np.array([0.0, 0.0, 0.02]),
        approach_direction_base=np.array([0.0, 0.0, -1.0]))
    np.testing.assert_allclose(other.planar_delta, result.planar_delta)
    assert result.planar_delta[1] == pytest.approx(0.0, abs=1e-9)
    assert result.planar_delta[2] == pytest.approx(0.0, abs=1e-9)


def test_desired_tcp_accounts_for_arbitrary_verified_contact_offset():
    rotation = Rotation.from_euler("y", 3.0, degrees=True).as_matrix()
    block = np.array([0.29, -0.16, 0.337])
    offset = np.array([0.0, 0.0, 0.029])

    tcp = desired_tcp_pose_for_grasp(block, rotation, offset)

    np.testing.assert_allclose(tcp @ [0.0, 0.0, 0.029, 1.0], np.append(block, 1.0))


def test_rejects_horizontal_approach_for_top_grasp():
    tcp = np.eye(4)
    tcp[:3, :3] = Rotation.from_euler("y", 90.0, degrees=True).as_matrix()
    with pytest.raises(ValueError, match="toward"):
        compute_grasp_center_alignment([0.3, -0.15, 0.025], tcp, [0, 0, 1], 0.0,
            tcp_to_grasp_center=np.zeros(3), approach_direction_base=np.array([1., 0., 0.]))
