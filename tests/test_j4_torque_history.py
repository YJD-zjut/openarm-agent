import importlib.util
import json
from pathlib import Path
import subprocess

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
HEADER = Path("/home/yjd/openarm_ws/src/openarm_ros2/openarm_hardware/include")
spec = importlib.util.spec_from_file_location("j4_torque", ROOT / "scripts/analyze_j4_torque_history.py")
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


@pytest.fixture(scope="module")
def native(tmp_path_factory):
    output = tmp_path_factory.mktemp("integral") / "replay"
    subprocess.run(["g++", "-std=c++17", "-Wall", "-Wextra", "-Werror", "-I"+str(HEADER),
        str(ROOT / "tests/native_j4_integral_replay.cpp"), "-o", str(output)], check=True)
    return output


@pytest.mark.parametrize("name", ["task_motion_x_plus2_02", "task_motion_x_plus2_03", "j4_only_01", "j4_negative_01", "j4_negative_supported_02", "j4_negative_no_contact_03"])
def test_native_existing_helper_accounts_for_recorded_history(native, name):
    rows = [json.loads(line) for line in (ROOT / f"logs/20261022_{name}.jsonl").read_text().splitlines()]
    result = module.analyze(rows, native)
    assert result["native_replay_max_error_nm"] < .002
    assert result["feedforward_minus_gravity_and_integral_max_abs_nm"] < 1e-12
    assert result["gravity_max_abs_nm"] < .25
    assert result["integral_range_nm"][1] < 1.5
    assert not result["physical_root_cause_verified"]
    for candidate in result["fixed_recorded_input_candidates"].values():
        assert not candidate["deployable"]
        assert not candidate["changed_motion_predicted"]


def test_retained_support_is_not_erased_in_either_candidate():
    trace = [dict(stamp=i*.01, target=0., error=0., integral_nm=.66) for i in range(100)]
    assert np.all(module.candidate_replay(trace, stationary_only=True) == .66)
    assert np.all(module.candidate_replay(trace, deadband=2*25/65535) == .66)


def test_slow_reference_is_eligible_in_existing_rule_but_not_stationary_candidate():
    trace = [dict(stamp=i*.01, target=.004*i*.01, error=.003, integral_nm=.66) for i in range(100)]
    assert module.candidate_replay(trace)[-1] > .69
    assert module.candidate_replay(trace, stationary_only=True)[-1] == .66


def test_lower_deadband_changes_unwinding_not_support_reset():
    trace = [dict(stamp=i*.01, target=0., error=-.001178, integral_nm=.66) for i in range(100)]
    original = module.candidate_replay(trace)
    candidate = module.candidate_replay(trace, deadband=2*25/65535)
    assert original[-1] == .66
    assert candidate[0] == .66
    assert 0 < candidate[-1] < .66
