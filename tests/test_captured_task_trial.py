import importlib.util
import json
from pathlib import Path

import pytest
import numpy as np
import yaml

from alignment.task_motion_metrics import TaskMotionCriteria

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("captured_trial", ROOT / "scripts/analyze_captured_task_trial.py")
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


def test_fd_flags_not_misread_as_payload():
    frame = module.parse_frame("(1792638990.253541) can0 006##57E7F7FF07228F7EF T")
    assert frame["data"].hex() == "7e7f7ff07228f7ef"
    assert frame["direction"] == "T"
    assert module.decode(frame)["position_code"] == 0x7e7f


def test_rx_status_and_motor_identity():
    frame = module.parse_frame("(1792638990.253425) can0 016##5167E7F7FF7EC1F1D R")
    decoded = module.decode(frame)
    assert decoded["status"] == 1
    assert decoded["motor_id"] == 6
    assert decoded["position_code"] == 0x7e7f


def test_drop_warning_is_not_silently_discarded():
    with pytest.raises(ValueError, match="dropped"):
        module.parse_frame("DROPCOUNT: dropped 4 CAN frames")


def test_recorded_bus_targets_and_task_failure():
    rows = [json.loads(line) for line in
            (ROOT / "logs/20261022_task_motion_x_plus2_03.jsonl").read_text().splitlines()]
    frames = [f for line in (ROOT / "logs/20261022_task_motion_x_plus2_03_can.log").read_text().splitlines()
              if (f := module.parse_frame(line))]
    criteria = TaskMotionCriteria(**yaml.safe_load(
        (ROOT / "config/magnetic_cube_task_acceptance.yaml").read_text())["response"])
    result = module.analyze(rows, frames, criteria)
    assert not result["response"]["task_response_passed"]
    assert "reverse_transient" in result["response"]["reasons"]
    assert result["hold"]["task_hold_signal_passed"]
    for joint in result["joints"]:
        assert joint["plateau_target_match_fraction"] == 1
        assert joint["command_cadence"]["max_gap_s"] < .02
        assert set(joint["feedback_status_counts"]) == {1}


def test_j4_diagnostic_is_not_misclassified_as_cartesian_trial():
    rows = [json.loads(line) for line in
            (ROOT / "logs/20261022_j4_only_01.jsonl").read_text().splitlines()]
    frames = [f for line in (ROOT / "logs/20261022_j4_only_01_can.log").read_text().splitlines()
              if (f := module.parse_frame(line))]
    criteria = TaskMotionCriteria(**yaml.safe_load(
        (ROOT / "config/magnetic_cube_task_acceptance.yaml").read_text())["response"])
    result = module.analyze(rows, frames, criteria)
    assert result["response"]["diagnostic"] == "j4_only"
    assert result["response"]["gain"] == pytest.approx(1.39874367)
    assert not result["response"]["endpoint_within_existing_0_001_rad"]
    assert result["response"]["other_joint_max_departure_rad"] < .001
    assert all(j["plateau_target_match_fraction"] == 1 for j in result["joints"])


@pytest.mark.parametrize("direction", [-1., 1.])
def test_synthetic_signed_joint_metrics(direction):
    # Synthetic signals only, never mislabeled as physical negative-trial data.
    samples = []
    for t in np.arange(0., 8.1, .1):
        q = [0.]*7
        q[3] = direction*.006*min(t/2.5, 1.)
        samples.append(dict(actual_source_stamp_sec=float(t), q=q))
    plan = dict(solution_rad=[0, 0, 0, direction*.006, 0, 0, 0],
                command_reference_delta_rad=[0, 0, 0, direction*.006, 0, 0, 0])
    result = module.joint_response(samples, plan, 0.)
    assert result["gain"] == pytest.approx(1.)
    assert result["peak_gain"] == pytest.approx(1.)
    assert result["opposite_excursion_rad"] == 0
    assert result["half_response_s"] < 2
    assert result["endpoint_within_existing_0_001_rad"]
    for row in samples:
        row["q"][3] *= -1
    wrong = module.joint_response(samples, plan, 0.)
    assert wrong["gain"] == pytest.approx(-1.)
    assert wrong["half_response_s"] is None
    assert wrong["opposite_excursion_rad"] == pytest.approx(.006)


def test_real_negative_trial_has_correct_frames_but_no_motion():
    rows = [json.loads(line) for line in
            (ROOT / "logs/20261022_j4_negative_01.jsonl").read_text().splitlines()]
    frames = [f for line in (ROOT / "logs/20261022_j4_negative_01_can.log").read_text().splitlines()
              if (f := module.parse_frame(line))]
    criteria = TaskMotionCriteria(**yaml.safe_load(
        (ROOT / "config/magnetic_cube_task_acceptance.yaml").read_text())["response"])
    result = module.analyze(rows, frames, criteria)
    assert result["response"]["command_from_actual_rad"] == pytest.approx(-.006)
    assert result["response"]["actual_final_delta_rad"] == 0
    assert result["response"]["half_response_s"] is None
    assert not result["response"]["endpoint_within_existing_0_001_rad"]
    assert all(j["plateau_target_match_fraction"] == 1 for j in result["joints"])
    assert result["hold"]["task_hold_signal_passed"]


def test_zero_initial_integral_supported_trial_still_fails_arrival():
    rows = [json.loads(line) for line in
            (ROOT / "logs/20261022_j4_negative_supported_02.jsonl").read_text().splitlines()]
    frames = [f for line in (ROOT / "logs/20261022_j4_negative_supported_02_can.log").read_text().splitlines()
              if (f := module.parse_frame(line))]
    criteria = TaskMotionCriteria(**yaml.safe_load(
        (ROOT / "config/magnetic_cube_task_acceptance.yaml").read_text())["response"])
    result = module.analyze(rows, frames, criteria)
    assert result["response"]["gain"] == pytest.approx(.508634063)
    assert result["response"]["two_code_onset_s"] > 3
    assert result["response"]["half_response_s"] > 5
    assert not result["response"]["endpoint_within_existing_0_001_rad"]
    assert all(j["plateau_target_match_fraction"] == 1 for j in result["joints"])
    assert result["hold"]["task_hold_signal_passed"]


def test_no_contact_trial_can_arrive_but_still_has_delayed_response():
    rows = [json.loads(line) for line in
            (ROOT / "logs/20261022_j4_negative_no_contact_03.jsonl").read_text().splitlines()]
    frames = [f for line in (ROOT / "logs/20261022_j4_negative_no_contact_03_can.log").read_text().splitlines()
              if (f := module.parse_frame(line))]
    criteria = TaskMotionCriteria(**yaml.safe_load(
        (ROOT / "config/magnetic_cube_task_acceptance.yaml").read_text())["response"])
    result = module.analyze(rows, frames, criteria)
    assert result["response"]["gain"] == pytest.approx(1.080847384)
    assert result["response"]["endpoint_within_existing_0_001_rad"]
    assert result["response"]["half_response_s"] > 6
    assert result["response"]["other_joint_max_departure_rad"] < .001
    assert all(j["plateau_target_match_fraction"] == 1 for j in result["joints"])
    assert result["hold"]["task_hold_signal_passed"]
