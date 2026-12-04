import numpy as np
import pytest
import json
from scipy.spatial.transform import Rotation

from src.teleop.pose_mapper import PoseMapper
from src.teleop.teleop_controller import TeleopController
from src.teleop.teleop_safety import SafetyFilter
from src.teleop.teleop_state_machine import TeleopState, TeleopStateMachine
from src.teleop.demo_recorder import DemoRecorder, pose6


def make_mapper() -> PoseMapper:
    return PoseMapper(
        np.diag([1.0, -1.0, 1.0]),
        {"normal": 1.0, "fine": 0.4},
        translation_deadband_m=0.0004,
    )


def make_pose(xyz=(0.0, 0.0, 0.5)) -> np.ndarray:
    pose = np.eye(4)
    pose[:3, 3] = xyz
    return pose


def test_relative_mapping_can_map_orientation() -> None:
    mapper = PoseMapper(
        np.diag([1.0, -1.0, 1.0]),
        {"normal": 1.0, "fine": 0.4},
        translation_deadband_m=0.0004,
        rotation_scales={"normal": 1.0, "fine": 0.5},
        rotation_deadband_rad=0.0,
        orientation_enabled=True,
    )
    left0 = make_pose()
    right0 = make_pose((0.2, -0.1, 0.4))
    right0[:3, :3] = Rotation.from_euler("xyz", [0.2, 0.1, -0.3]).as_matrix()
    left = left0.copy()
    left[:3, :3] = Rotation.from_euler("xyz", [0.1, -0.2, 0.3]).as_matrix()
    mapper.begin(left0, right0)

    target = mapper.target(left)

    delta = Rotation.from_matrix(left[:3, :3]).as_rotvec()
    delta = Rotation.from_rotvec(delta).as_matrix()
    np.testing.assert_allclose(target[:3, :3], right0[:3, :3] @ delta, atol=1e-8)
    np.testing.assert_allclose(target[:3, :3].T @ target[:3, :3], np.eye(3), atol=1e-8)


def test_relative_mapping_is_deterministic_and_keeps_orientation_fixed() -> None:
    mapper = make_mapper()
    left0 = make_pose((0.2, 0.3, 0.5))
    right0 = make_pose((-0.2, -0.3, 0.6))
    mapper.begin(left0, right0)
    left = left0.copy()
    left[:3, 3] += [0.01, 0.02, -0.003]

    target1 = mapper.target(left)
    target2 = mapper.target(left)
    np.testing.assert_allclose(target1, target2)
    np.testing.assert_allclose(target1[:3, 3], [-0.19, -0.32, 0.597])
    np.testing.assert_allclose(target1[:3, :3], right0[:3, :3])


def test_fine_mode_rebase_has_no_target_jump() -> None:
    mapper = make_mapper()
    left0, right0 = make_pose(), make_pose((0.1, 0.0, 0.5))
    mapper.begin(left0, right0)
    left = left0.copy()
    left[0, 3] += 0.02
    before = mapper.target(left)
    mapper.set_mode("fine", left, before)
    after = mapper.target(left)
    np.testing.assert_allclose(after, before)
    left[0, 3] += 0.01
    np.testing.assert_allclose(mapper.target(left)[0, 3] - before[0, 3], 0.004)


def test_clutch_recenter_preserves_target_and_restarts_mapping_origin() -> None:
    mapper = make_mapper()
    controller = TeleopController(
        mapper,
        SafetyFilter([-1, -1, 0], [1, 1, 1], max_translation_step_m=0.1),
    )
    left, right = make_pose(), make_pose((0.2, 0.0, 0.5))
    controller.begin(left, right)
    left[0, 3] += 0.02
    first = controller.update(left).target
    left_recentered = left.copy()
    left_recentered[1, 3] += 0.1
    controller.recenter(left_recentered)
    still = controller.mapper.target(left_recentered)
    np.testing.assert_allclose(still, first)
    left_recentered[2, 3] += 0.01
    next_target = controller.mapper.target(left_recentered)
    np.testing.assert_allclose(next_target[:3, 3] - first[:3, 3], [0, 0, 0.01])


def test_safety_filter_limits_step_and_blocks_workspace_escape() -> None:
    safety = SafetyFilter([-0.2, -0.2, 0.1], [0.2, 0.2, 1.0], 0.002)
    previous = make_pose()
    proposed = previous.copy()
    proposed[:3, 3] += [0.003, 0.004, 0.0]
    limited = safety.apply(previous, proposed)
    assert limited.accepted and limited.step_limited
    assert np.isclose(np.linalg.norm(limited.target[:3, 3] - previous[:3, 3]), 0.002)

    outside = proposed.copy()
    outside[0, 3] = 0.3
    rejected = safety.apply(previous, outside)
    assert not rejected.accepted
    assert rejected.blocked_reason == "workspace_bounds"
    np.testing.assert_allclose(rejected.target, previous)


def test_state_machine_episode_pause_clutch_and_stop() -> None:
    machine = TeleopStateMachine()
    machine.start_episode("ep1")
    assert machine.state == TeleopState.ARMED
    machine.toggle_teleop()
    machine.begin_clutch()
    assert machine.state == TeleopState.PAUSED and machine.clutch_active
    machine.finish_clutch()
    assert machine.state == TeleopState.TELEOP and not machine.clutch_active
    assert machine.change_mode() == "fine"
    machine.end_episode()
    assert machine.state == TeleopState.IDLE
    machine.stop()
    assert machine.state == TeleopState.STOPPED


def test_resume_discards_old_target_backlog_and_preserves_fine_scale() -> None:
    controller = TeleopController(make_mapper(), SafetyFilter([-1, -1, 0], [1, 1, 1], 0.1))
    leader, actual = make_pose(), make_pose((0.2, 0.0, 0.5))
    controller.begin(leader, actual)
    controller.set_mode('fine', leader)
    leader[0, 3] += .1
    controller.update(leader)
    controller.resume_at_actual(leader, actual)
    np.testing.assert_allclose(controller.update(leader).target, actual)
    assert controller.mapper.mode == 'fine'


def test_orientation_only_reanchors_without_xyz_jump() -> None:
    mapper = PoseMapper(np.eye(3), {"normal": 1.0, "fine": 0.4}, 0.0,
                        rotation_scales={"normal": 1.0, "fine": 0.4}, orientation_enabled=True)
    controller = TeleopController(mapper, SafetyFilter([-1, -1, -1], [1, 1, 1], .1,
                                orientation_enabled=True, max_rotation_step_rad=.2))
    leader = make_pose()
    right = make_pose((.2, -.1, .5))
    controller.begin(leader, right)
    assert controller.toggle_orientation_only(leader)
    np.testing.assert_allclose(controller.update(leader).target, right)
    leader[:3, 3] += [.03, -.02, .01]
    leader[:3, :3] = Rotation.from_euler("z", .1).as_matrix()
    rotated = controller.update(leader).target
    np.testing.assert_allclose(rotated[:3, 3], right[:3, 3])
    assert Rotation.from_matrix(rotated[:3, :3]).magnitude() > .09
    assert not controller.toggle_orientation_only(leader)
    np.testing.assert_allclose(controller.update(leader).target, rotated)
    leader[0, 3] += .01
    assert controller.update(leader).target[0, 3] > rotated[0, 3]


def test_target_smoothing_reduces_small_pose_jumps_and_converges() -> None:
    mapper = PoseMapper(np.eye(3), {"normal": 1.0}, 0.0,
                        rotation_scales={"normal": 1.0}, orientation_enabled=True)
    controller = TeleopController(mapper, SafetyFilter([-1, -1, -1], [1, 1, 1], .1,
                                orientation_enabled=True, max_rotation_step_rad=.3), .5)
    leader = make_pose()
    controller.begin(leader, make_pose())
    leader[0, 3] += .01
    leader[:3, :3] = Rotation.from_euler('z', .1).as_matrix()
    first = controller.update(leader).target
    assert first[0, 3] == pytest.approx(.005)
    assert Rotation.from_matrix(first[:3, :3]).magnitude() == pytest.approx(.05)
    for _ in range(10):
        last = controller.update(leader).target
    assert last[0, 3] == pytest.approx(.01, abs=1e-5)
    assert Rotation.from_matrix(last[:3, :3]).magnitude() == pytest.approx(.1, abs=1e-4)


def test_recorder_pairs_observation_with_next_command_delta(tmp_path) -> None:
    recorder = DemoRecorder(tmp_path)
    recorder.begin("episode-test", {"mode": "dry_run"})
    recorder.capture_observation(timestamp=10.0, right_command_tcp=pose6(make_pose()))
    recorder.label_pending(np.array([0.001, 0, 0, 0, 0, 0]))
    recorder.capture_observation(timestamp=10.05, right_command_tcp=pose6(make_pose((0.001, 0, 0.5))))
    output = recorder.finish("success", 10.1)
    payload = json.loads(output.read_text())
    assert len(payload["samples"]) == 1
    assert payload["samples"][0]["timestamp"] == 10.0
    assert payload["samples"][0]["action_semantics"].startswith("observation_t_to_command")
    np.testing.assert_allclose(payload["samples"][0]["action_delta_tcp"], [0.001, 0, 0, 0, 0, 0])
