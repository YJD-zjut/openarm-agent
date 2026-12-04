from pathlib import Path

import pytest

from src.controllers.joint_response_identification import analyze_breakaway_trials


def test_classifies_unresolved_quantized_and_discontinuous_responses() -> None:
    payload = {
        "arm_side": "right",
        "trials": [
            {
                "joint_index": 4,
                "direction": 1,
                "command_amplitude_rad": 0.010,
                "actual_joint_delta_rad": 0.0,
            },
            {
                "joint_index": 6,
                "direction": 1,
                "command_amplitude_rad": 0.008,
                "actual_joint_delta_rad": 0.000381,
            },
            {
                "joint_index": 6,
                "direction": -1,
                "command_amplitude_rad": 0.006,
                "actual_joint_delta_rad": -0.003433,
            },
        ],
    }

    result = analyze_breakaway_trials([(Path("sample.json"), payload)])

    assert result["enabled"] is False
    assert result["model_usable_for_cartesian_servo"] is False
    assert result["joints"]["4"]["directions"]["positive"]["status"] == "unresolved"
    assert (
        result["joints"]["6"]["directions"]["positive"]["status"]
        == "quantized_small_response"
    )
    assert (
        result["joints"]["6"]["directions"]["negative"]["status"]
        == "discontinuous_jump"
    )
    assert result["joints"]["6"]["directions"]["positive"][
        "command_to_response_ratio"
    ] == pytest.approx(0.008 / 0.000381)


def test_rejects_logs_from_different_arms() -> None:
    left = {"arm_side": "left", "trials": []}
    right = {"arm_side": "right", "trials": []}

    with pytest.raises(ValueError, match="same arm"):
        analyze_breakaway_trials(
            [(Path("left.json"), left), (Path("right.json"), right)]
        )
