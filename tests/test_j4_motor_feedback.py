import importlib
import json
from pathlib import Path
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def module(monkeypatch):
    monkeypatch.syspath_prepend(str(ROOT / "scripts"))
    return importlib.import_module("check_j4_motor_response_offline")


@pytest.mark.parametrize("name", ["task_motion_x_plus2_03", "j4_only_01", "j4_negative_01", "j4_negative_supported_02"])
def test_recorded_j4_effort_responds_without_proving_mechanical_freedom(module, name):
    rows = [json.loads(s) for s in (ROOT / f"logs/20261022_{name}.jsonl").read_text().splitlines()]
    start = next(r["actual_source_stamp_sec"] for r in rows if r["event"] == "send_requested")
    end = [r["actual_source_stamp_sec"] for r in rows if r["event"] == "response"][-1]
    frames = [f for line in (ROOT / f"logs/20261022_{name}_can.log").read_text().splitlines()
              if (f := module.parse_frame(line))]
    result = module.inspect(frames, start, end, pmax=12.5, vmax=10., tmax=28.)
    assert result["paired_frames"] >= 799
    assert result["reported_minus_estimate_mae_nm"] < .03
    assert result["effort_correlation"] > .99
    assert set(result["status_counts"]) == {1}
    assert result["special_control_frames"] == 0
    assert not result["independent_force_measurement"]
    assert not result["mechanical_obstruction_excluded"]
    if name == "j4_negative_01":
        assert result["actual_position_span_rad"] == 0


def test_constant_effort_does_not_fabricate_correlation(module):
    frames = [dict(timestamp=0., can_id=4, direction="T", data=bytes.fromhex("7fff7ff1eb75b7ff"))]
    for stamp in (.005, .015):
        frames.append(dict(timestamp=stamp, can_id=20, direction="R", data=bytes.fromhex("147fff7ff7ff1f1e")))
    result = module.inspect(frames, 0., .02, pmax=12.5, vmax=10., tmax=28.)
    assert result["effort_correlation"] is None


def test_feedback_id_mismatch_is_rejected(module):
    frames = [dict(timestamp=.01, can_id=20, direction="R", data=bytes.fromhex("157fff7ff7ff1f1e"))]
    with pytest.raises(ValueError, match="motor ID"):
        module.inspect(frames, 0., .02, pmax=12.5, vmax=10., tmax=28.)


def test_old_unmatched_profile_not_silently_accepted(tmp_path):
    output = tmp_path / "not_created.json"
    result = subprocess.run([sys.executable, str(ROOT / "scripts/check_j4_motor_response_offline.py"),
        "--encoding-readback", str(ROOT / "logs/20261020_right_motor_encoding_parameters_02.json"),
        "--case", str(ROOT / "logs/20261022_j4_negative_supported_02.jsonl"),
        str(ROOT / "logs/20261022_j4_negative_supported_02_can.log"), "--output", str(output)],
        capture_output=True, text=True)
    assert result.returncode != 0
    assert "readback did not match" in result.stderr
    assert not output.exists()
