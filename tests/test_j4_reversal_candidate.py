import importlib.util
import json
from pathlib import Path
import subprocess

import pytest

ROOT = Path(__file__).resolve().parents[1]
HEADER = Path("/home/yjd/openarm_ws/src/openarm_ros2/openarm_hardware/include")
spec = importlib.util.spec_from_file_location("j4_candidate_review", ROOT / "scripts/analyze_j4_torque_history.py")
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


@pytest.fixture(scope="module")
def binaries(tmp_path_factory):
    directory = tmp_path_factory.mktemp("j4_candidate")
    outputs = []
    for source in ("native_j4_integral_replay.cpp", "native_j4_candidate_replay.cpp",
                   "test_offline_j4_reversal_candidate.cpp"):
        binary = directory / source.replace(".cpp", "")
        subprocess.run(["g++", "-std=c++17", "-Wall", "-Wextra", "-Werror", "-I"+str(HEADER),
                        str(ROOT / "tests" / source), "-o", str(binary)], check=True)
        outputs.append(binary)
    return outputs


def test_native_j4_candidate_contract(binaries):
    result = subprocess.run([str(binaries[2])], check=True, capture_output=True, text=True)
    assert "no motor safety claim" in result.stdout


@pytest.mark.parametrize("name", ["task_motion_x_plus2_02", "task_motion_x_plus2_03", "j4_only_01", "j4_negative_01", "j4_negative_supported_02"])
def test_candidate_keeps_continuity_but_does_not_certify_support(binaries, name):
    rows = [json.loads(s) for s in (ROOT / f"logs/20261022_{name}.jsonl").read_text().splitlines()]
    report = module.analyze(rows, binaries[0], binaries[1])
    candidate = report["fixed_recorded_input_candidates"]["j4_confirmed_reversal_candidate"]
    assert candidate["initial_output_minus_retained_nm"] == 0
    assert candidate["disabled_native_parity_max_nm"] < 1e-9
    assert candidate["cancel_measured_hold_output_change_nm"] == 0
    assert not candidate["support_preservation_verified"]
    assert not candidate["changed_motion_predicted"]
    assert not candidate["deployable"]
    if name in ("j4_only_01", "j4_negative_01"):
        assert candidate["max_feedforward_departure_from_recorded_nm"] > .4
    if name == "j4_negative_supported_02":
        assert candidate["candidate_minus_disabled_replay_max_nm"] == 0
