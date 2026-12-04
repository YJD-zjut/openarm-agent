import importlib.util
import json
from pathlib import Path
import subprocess

import pytest

ROOT = Path(__file__).resolve().parents[1]
SDK = Path("/home/yjd/openarm_ws/src/openarm_can")
spec = importlib.util.spec_from_file_location("motor_replay", ROOT / "scripts/analyze_trial_motor_path.py")
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


@pytest.fixture(scope="module")
def codec(tmp_path_factory):
    binary = tmp_path_factory.mktemp("native_codec") / "codec"
    subprocess.run(["g++", "-std=c++17", "-Wall", "-Wextra", "-Werror",
        "-I" + str(SDK / "include"), str(ROOT / "tests/native_mit_encode_replay.cpp"),
        str(SDK / "src/openarm/damiao_motor/dm_motor.cpp"),
        str(SDK / "src/openarm/damiao_motor/dm_motor_control.cpp"), "-o", str(binary)], check=True)
    return binary


def evidence():
    return [json.loads(line) for line in
            (ROOT / "logs/20261022_task_motion_x_plus2_02.jsonl").read_text().splitlines()]


def test_recorded_target_survives_native_codec(codec):
    result = module.analyze(evidence(), codec)
    assert not result["physical_root_cause_verified"]
    assert not result["execution_authorized"]
    for joint in result["joints"]:
        assert joint["reference_endpoint_error_rad"] == 0
        assert joint["host_mit_endpoint_error_rad"] == 0
        assert joint["max_sdk_position_quantization_error_rad"] <= 25/65535 + 1e-12
    assert [result["joints"][i-1]["sdk_position_code_change"] for i in (4, 6, 7)] == [15, -9, -19]


def test_no_response_does_not_produce_diagnosis(codec):
    rows = [r for r in evidence() if r["event"] != "response"]
    with pytest.raises(ValueError, match="No response"):
        module.analyze(rows, codec)


def test_feedback_gap_cannot_be_hidden(codec):
    rows = evidence()
    index = next(i for i, row in enumerate(rows) if row["event"] == "response")
    rows[index]["actual_source_stamp_sec"] -= 1.
    with pytest.raises(ValueError, match="Discontinuous"):
        module.analyze(rows, codec)
