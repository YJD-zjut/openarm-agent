from dataclasses import replace

import numpy as np
import pytest
from scipy.spatial.transform import Rotation

from planning.task_aware_grasp_planner import BlockPose, RobotState, TaskAwareGraspPlanner
from skills.reorient_cube import plan_reorientation


def rig():
    planner = TaskAwareGraspPlanner(tcp_to_grasp_center=np.array([0., 0., .015]))
    block = BlockPose(np.array([.35, -.18, .025]), np.array([0., 0., 0., 1.]), yaw_uncertainty_rad=0.0)
    tcp = np.eye(4)
    tcp[:3, 3] = [.20, -.18, .30]
    state = RobotState(
        joints=np.zeros(7), joint_lower=np.full(7, -np.pi), joint_upper=np.full(7, np.pi), tcp_pose=tcp,
        workspace_min=np.array([-1., -1., 0.]), workspace_max=np.array([1., 1., 1.]),
        table_z_m=0., max_gripper_opening_m=.09, grasp_center_verified=True,
        ik_solver=lambda pose, seed: seed.copy(),
        collision_check=lambda tcp_pose, cube_pose, phase: True,
        path_check=lambda poses, joints: True,
    )
    return planner, block, state


@pytest.mark.parametrize('direction,forbidden_axis', [
    ([1, 0, 0], 'X'), ([-1, 0, 0], 'X'),
    ([0, 1, 0], 'Y'), ([0, -1, 0], 'Y'),
    ([0, 0, 1], 'Z'), ([0, 0, -1], 'Z'),
])
def test_six_lattice_directions_keep_attachment_face_open(direction, forbidden_axis):
    planner, block, state = rig()
    direction = np.array(direction, dtype=float)
    plans = planner.plan_candidates(block, direction, state)
    assert plans and plans[0].valid
    assert all(p.grasp_axis != forbidden_axis for p in plans)
    for plan in plans:
        assert np.dot(plan.attachment_face_world, direction) == pytest.approx(-1.)
        assert planner.check_attachment_clearance(np.eye(3)[planner.AXES.index(plan.grasp_axis)], plan.attachment_face_local)
        post_block = plan.post_grasp_pose @ np.linalg.inv(plan.grasp_pose) @ block.transform()
        np.testing.assert_allclose(post_block[:3, :3] @ plan.attachment_face_local, -direction, atol=1e-8)


def test_rotated_cube_uses_local_face_and_preserves_grasp_transform():
    planner, block, state = rig()
    rotated = replace(block, quaternion_xyzw=Rotation.from_euler('z', 35, degrees=True).as_quat())
    plan = planner.plan_grasp(rotated, np.array([1., 0., 0.]), state)
    assert plan.valid
    assert plan.grasp_axis != 'X'
    np.testing.assert_allclose(plan.grasp_pose @ np.array([0., 0., .015, 1.]),
                               np.append(rotated.position, 1.))
    block_in_gripper = np.linalg.inv(plan.grasp_pose) @ rotated.transform()
    post_block = plan.post_grasp_pose @ block_in_gripper
    np.testing.assert_allclose(post_block[:3, :3] @ plan.attachment_face_local, [-1., 0., 0.], atol=1e-8)


def test_unverified_geometry_and_missing_checks_cannot_be_executable():
    planner, block, state = rig()
    direction = np.array([1., 0., 0.])
    unverified = planner.plan_grasp(block, direction, replace(state, grasp_center_verified=False))
    assert not unverified.valid and unverified.reason == 'grasp_center_unverified'
    unchecked = planner.plan_grasp(block, direction, replace(state, ik_solver=None))
    assert not unchecked.valid and unchecked.reason == 'execution_checks_missing'
    blocked = planner.plan_grasp(block, direction, replace(state, path_check=lambda poses, joints: False))
    assert not blocked.valid and blocked.reason == 'path_collision'


def test_top_down_grasp_rejects_fingertip_below_table():
    planner, block, state = rig()
    centered_tcp = TaskAwareGraspPlanner(tcp_to_grasp_center=np.zeros(3))
    plans = centered_tcp.plan_candidates(block, np.array([1., 0., 0.]), state)
    top_down = [plan for plan in plans if plan.grasp_pose[2, 2] < -.9]
    assert top_down
    assert all(not plan.valid and plan.reason == 'fingertip_below_table' for plan in top_down)

    raised_tcp = planner.plan_candidates(block, np.array([1., 0., 0.]), state)
    assert any(plan.valid and plan.grasp_pose[2, 2] < -.9 for plan in raised_tcp)


def test_rejects_bad_direction_and_too_narrow_gripper():
    planner, block, state = rig()
    with pytest.raises(ValueError, match='axis aligned'):
        planner.plan_grasp(block, np.array([.70710678, .70710678, 0.]), state)
    blocked = planner.plan_grasp(block, np.array([1., 0., 0.]), replace(state, max_gripper_opening_m=.045))
    assert not blocked.valid and blocked.reason == 'gripper_opening'


def test_ik_result_outside_urdf_joint_bounds_is_rejected():
    planner, block, state = rig()
    invalid = planner.plan_grasp(block, np.array([1., 0., 0.]),
                                 replace(state, ik_solver=lambda pose, seed: np.full(7, 4.)))
    assert not invalid.valid and invalid.reason == 'joint_limits'


def test_center_only_and_uncertain_face_direction_cannot_be_executed():
    planner, block, state = rig()
    with pytest.raises(ValueError, match='face directions are unknown'):
        planner.plan_grasp(replace(block, quaternion_xyzw=None), np.array([1., 0., 0.]), state)
    uncertain = planner.plan_grasp(replace(block, yaw_uncertainty_rad=np.deg2rad(20)),
                                    np.array([1., 0., 0.]), state)
    assert not uncertain.valid and uncertain.reason == 'face_direction_uncertain'
    unverified = planner.plan_grasp(BlockPose(block.position, block.quaternion_xyzw), np.array([1., 0., 0.]), state)
    assert not unverified.valid and unverified.reason == 'face_direction_uncertain'


def test_aligned_face_skips_reorientation_and_off_axis_face_requests_it():
    planner, block, state = rig()
    aligned = planner.plan_grasp(block, np.array([1., 0., 0.]), state)
    assert aligned.valid and not aligned.reorientation_required
    np.testing.assert_allclose(aligned.post_grasp_pose, aligned.lift_pose)
    rotated = replace(block, quaternion_xyzw=Rotation.from_euler('z', 30, degrees=True).as_quat())
    correction = planner.plan_grasp(rotated, np.array([1., 0., 0.]), state)
    assert correction.valid and correction.reorientation_required
    assert correction.reorientation_angle_rad == pytest.approx(np.deg2rad(30), abs=1e-8)
    assert not np.allclose(correction.post_grasp_pose, correction.lift_pose)


def test_reorientation_preserves_cube_pose_in_gripper():
    tcp = np.eye(4)
    tcp[:3, 3] = [.2, -.2, .4]
    block = np.eye(4)
    block[:3, 3] = [.21, -.2, .4]
    block[:3, :3] = Rotation.from_euler('z', 25, degrees=True).as_matrix()
    before = np.linalg.inv(tcp) @ block
    result = plan_reorientation(tcp, block, np.array([-1., 0., 0.]), np.array([1., 0., 0.]))
    assert result.required
    np.testing.assert_allclose(np.linalg.inv(result.post_grasp_pose) @ result.post_block_pose, before, atol=1e-9)
    np.testing.assert_allclose(result.post_block_pose[:3, :3] @ [-1., 0., 0.], [-1., 0., 0.], atol=1e-9)


def test_observation_keeps_center_and_face_uncertainty_separate():
    planner, block, state = rig()
    observation = {
        'center_valid': True,
        'base_frame_verified': True,
        'center_base_xyz': block.position.tolist(),
        'quaternion_base_block_xyzw': block.quaternion_xyzw.tolist(),
        'grasp_orientation_uncertainty_deg': 45.0,
    }
    estimate = BlockPose.from_observation(observation)
    plan = planner.plan_grasp(estimate, np.array([1., 0., 0.]), state)
    assert not plan.valid and plan.reason == 'face_direction_uncertain'
    with pytest.raises(ValueError, match='center'):
        BlockPose.from_observation({**observation, 'center_valid': False})
    with pytest.raises(ValueError, match='camera-to-base'):
        BlockPose.from_observation({**observation, 'base_frame_verified': False})
    with pytest.raises(ValueError, match='uncertainty'):
        BlockPose.from_observation({key: value for key, value in observation.items()
                                    if key != 'grasp_orientation_uncertainty_deg'})


def test_ninety_degree_cube_symmetry_does_not_force_reorientation():
    planner, block, state = rig()
    quarter_turn = replace(block, quaternion_xyzw=Rotation.from_euler('z', 90, degrees=True).as_quat())
    plan = planner.plan_grasp(quarter_turn, np.array([1., 0., 0.]), state)
    assert plan.valid and not plan.reorientation_required
    closing_world = quarter_turn.transform()[:3, planner.AXES.index(plan.grasp_axis)]
    assert abs(np.dot(closing_world, [1., 0., 0.])) < 1e-8
