from pathlib import Path
import json
import subprocess
import sys

import numpy as np
import pytest

from alignment.probe_ik import solve_probe_ik
from alignment.task_trial_contract import prepare_trial, check_actual_envelope, goal_uuid_values, make_goal
from controllers.serial_chain_kinematics import SerialChainKinematics

ROOT = Path(__file__).resolve().parents[1]


def test_ros_uuid_is_json_serializable():
    uuid = np.arange(16, dtype=np.uint8)
    assert json.loads(json.dumps(goal_uuid_values(uuid))) == list(range(16))


def test_invalid_uuid_rejected():
    with pytest.raises(ValueError):
        goal_uuid_values([0] * 15)


def test_observe_only_cannot_execute(tmp_path):
    output = tmp_path / "not_created.jsonl"
    result = subprocess.run([sys.executable, str(ROOT / "scripts/run_single_task_motion_trial.py"),
        "--output", str(output), "--observe-only", "--execute"], text=True, capture_output=True)
    assert result.returncode == 2
    assert "Read-only observation cannot execute" in result.stderr
    assert not output.exists()


@pytest.fixture
def candidate():
    kin = SerialChainKinematics.from_urdf_file(
        ROOT / "generated/v10_bimanual_stock_d435_gravity_candidate.urdf", "right")
    q = np.array([-.103189, .054742, .072671, .121500, .370603, -.146677, -.000954])
    pose = kin.forward(q)
    solution = solve_probe_ik(kin, q, pose[:3, 3] + [.002, 0, 0], pose[:3, :3])
    return kin, q, solution


def test_absolute_solution_and_continuous_entry(candidate):
    kin, q, solution = candidate
    reference = q + .0001
    plan = prepare_trial(kin, q, reference, solution, [.002, 0, 0])
    assert plan["points"][0] == dict(seconds=0., positions=reference.tolist())
    assert plan["points"][-1]["positions"] == solution.tolist()
    assert plan["points"][-1]["seconds"] == 20.
    assert not plan["execution_authorized"]
    check_actual_envelope(plan, kin, q)


@pytest.mark.parametrize("delta", [[.003, 0, 0], [0, .002, 0], [float("nan"), 0, 0]])
def test_no_expanded_motion(candidate, delta):
    kin, q, solution = candidate
    with pytest.raises(ValueError):
        prepare_trial(kin, q, q, solution, delta)


def test_wrong_endpoint_rejected(candidate):
    kin, q, _ = candidate
    with pytest.raises(ValueError, match="endpoint"):
        prepare_trial(kin, q, q, q, [.002, 0, 0])


def test_excessive_reference_step_rejected(candidate):
    kin, q, solution = candidate
    reference = q.copy()
    reference[6] += .009
    with pytest.raises(ValueError, match="Absolute joint step"):
        prepare_trial(kin, q, reference, solution, [.002, 0, 0])


def test_actual_tracking_fault_rejected(candidate):
    kin, q, solution = candidate
    plan = prepare_trial(kin, q, q, solution, [.002, 0, 0])
    changed = q.copy()
    changed[0] += .1
    with pytest.raises(RuntimeError):
        check_actual_envelope(plan, kin, changed)


def test_ros_goal_has_absolute_endpoint_and_zero_time_entry(candidate):
    kin, q, solution = candidate
    goal = make_goal(prepare_trial(kin, q, q, solution, [.002, 0, 0]), kin.joint_names)
    assert goal.trajectory.points[0].time_from_start.sec == 0
    assert goal.trajectory.points[0].time_from_start.nanosec == 0
    assert list(goal.trajectory.points[-1].positions) == solution.tolist()
    assert goal.trajectory.points[-1].time_from_start.sec == 20
