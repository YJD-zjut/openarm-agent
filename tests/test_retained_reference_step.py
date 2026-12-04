import json
from pathlib import Path

import numpy as np
import pytest
from scipy.spatial.transform import Rotation

from alignment.retained_reference_step import plan_retained_step
from alignment.probe_ik import solve_probe_ik
from controllers.serial_chain_kinematics import SerialChainKinematics
from scripts.screen_retained_feedback_step import fresh_states

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def case():
    plan = json.loads((ROOT / "logs/fixed_air_x20_plan_20261102_variability_01.json").read_text())
    kin = SerialChainKinematics.from_urdf_file(ROOT / "generated/v10_bimanual_stock_gravity.urdf", "right")
    actual = np.asarray(plan["right"]["actual_rad"])
    reference = np.asarray(plan["right"]["command_rad"])
    pose = kin.forward(actual)
    kwargs = dict(max_cartesian_step_m=.001, max_joint_step_rad=.012,
                  max_total_joint_rad=.05, max_reference_error_rad=.06,
                  min_progress_m=.0002)
    return kin, actual, reference, pose, kwargs


def test_candidate_preserves_retained_reference_and_is_not_executable(case):
    kin, actual, reference, pose, limits = case
    result = plan_retained_step(kin, actual, reference, reference,
                                pose[:3, 3] + [.02, 0, 0], pose[:3, :3], **limits)
    assert result["status"] == "candidate_only"
    assert result["execution_allowed"] is False
    assert np.allclose(result["reference_command_rad"], reference + result["command_delta_rad"])
    assert np.allclose(result["desired_actual_step_xyz_m"], [.001, 0, 0])
    assert np.max(np.abs(result["command_delta_rad"])) < .012


def test_already_aligned_keeps_reference_unchanged(case):
    kin, actual, reference, pose, limits = case
    result = plan_retained_step(kin, actual, reference, reference,
                                pose[:3, 3], pose[:3, :3], **limits)
    assert result["status"] == "within_threshold"
    assert result["reference_command_rad"] == reference.tolist()


def test_no_actual_progress_blocks_another_command(case):
    kin, actual, reference, pose, limits = case
    with pytest.raises(RuntimeError, match="no forward progress"):
        plan_retained_step(kin, actual, reference, reference,
                           pose[:3, 3] + [.02, 0, 0], pose[:3, :3],
                           previous_actual_rad=actual,
                           previous_direction_xyz=[1, 0, 0], **limits)


def test_next_step_uses_new_feedback_and_new_retained_reference(case):
    kin, actual, reference, pose, limits = case
    goal = pose[:3, 3] + [.02, 0, 0]
    first = plan_retained_step(kin, actual, reference, reference,
                               goal, pose[:3, :3], **limits)
    moved_actual = solve_probe_ik(kin, actual, pose[:3, 3] + [.0003, 0, 0], pose[:3, :3])
    next_reference = np.asarray(first["reference_command_rad"])
    second = plan_retained_step(kin, moved_actual, next_reference, reference,
                                goal, pose[:3, :3], previous_actual_rad=actual,
                                previous_direction_xyz=first["desired_actual_step_xyz_m"], **limits)
    assert np.allclose(second["reference_command_rad"],
                       next_reference + second["command_delta_rad"])
    assert second["actual_error_xyz_m"][0] < first["actual_error_xyz_m"][0]


def test_joint_step_and_cumulative_limits_are_independent(case):
    kin, actual, reference, pose, limits = case
    with pytest.raises(RuntimeError, match="Joint command step"):
        plan_retained_step(kin, actual, reference, reference,
                           pose[:3, 3] + [.02, 0, 0], pose[:3, :3],
                           **(limits | {"max_cartesian_step_m": .002}))
    with pytest.raises(RuntimeError, match="Cumulative command"):
        plan_retained_step(kin, actual, reference, reference,
                           pose[:3, 3] + [.02, 0, 0], pose[:3, :3],
                           **(limits | {"max_total_joint_rad": .005}))


def test_orientation_and_tracking_error_guards(case):
    kin, actual, reference, pose, limits = case
    tilted = pose[:3, :3] @ Rotation.from_euler("z", 1, degrees=True).as_matrix()
    with pytest.raises(RuntimeError, match="orientation"):
        plan_retained_step(kin, actual, reference, reference,
                           pose[:3, 3] + [.02, 0, 0], tilted, **limits)
    with pytest.raises(RuntimeError, match="tracking error"):
        plan_retained_step(kin, actual, reference, reference,
                           pose[:3, 3] + [.02, 0, 0], pose[:3, :3],
                           **(limits | {"max_reference_error_rad": .01}))


def test_live_screen_rejects_stale_or_missing_state():
    left = {"capture_completed_monotonic": 10., "feedback_age_sec": [.01] * 7,
            "actual_span_rad": [0.] * 7, "states": [0] * 7}
    right = {**left, "states": [1] * 7, "command_age_sec": [.01] * 7}
    fresh_states(left, right, 10.1)
    with pytest.raises(RuntimeError, match="expired"):
        fresh_states(left, right, 10.3)
    with pytest.raises(RuntimeError, match="reference is stale"):
        fresh_states(left, right | {"command_age_sec": None}, 10.1)
    with pytest.raises(RuntimeError, match="moving"):
        fresh_states(left, right | {"actual_span_rad": [.004] + [0.] * 6}, 10.1)
