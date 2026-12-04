import json
from pathlib import Path
import subprocess
import sys
import yaml


def repo_root() -> Path:
    return Path(__file__).resolve().parents[1]


def run_script(script_name: str, *args: str):
    repo = repo_root()
    return subprocess.run(
        [sys.executable, str(repo / "scripts" / script_name), *args],
        cwd=repo,
        capture_output=True,
        text=True,
        check=False,
    )


def load_latest_run() -> dict:
    latest = repo_root() / "logs" / "latest_run.json"
    assert latest.exists(), "latest_run.json was not created"
    return json.loads(latest.read_text(encoding="utf-8"))


def active_assembly_strategy() -> str:
    cfg = yaml.safe_load((repo_root() / "config" / "dual_arm_config.yaml").read_text(encoding="utf-8"))
    return cfg["assembly_strategy"]["active"]


def test_dual_arm_instruction_parse_expands_stabilization_steps():
    result = run_script(
        "run_vlm_instruction_parse.py",
        "--instruction",
        "把红色积木连接到蓝色积木上",
    )
    assert result.returncode == 0, result.stderr + result.stdout
    payload = json.loads(result.stdout)
    skills = [item["skill"] for item in payload["executable_skill_plan"]]
    if active_assembly_strategy() == "air_bimanual":
        assert skills[:3] == ["detect_blocks", "grasp_block", "grasp_target_block"]
        assert "move_source_to_pre_insert" in skills
        assert "guarded_insert" in skills
        assert skills[-2:] == ["release_block", "verify_connection"]
    else:
        assert skills[:3] == [
            "detect_blocks",
            "move_to_target_block_for_stabilization",
            "stabilize_target_block",
        ]
        assert skills[-2:] == ["release_target_block", "verify_connection"]


def test_dual_arm_mock_demo_runs_and_logs_arm_fields():
    result = run_script(
        "run_dual_arm_stage4_demo.py",
        "--demo_task",
        "connect_red_to_blue_from_instruction",
        "--mode",
        "mock",
    )
    assert result.returncode == 0, result.stderr + result.stdout
    run_data = load_latest_run()
    assert run_data["detector_used"] == "yolo_detector"
    assert run_data["dual_arm_enabled"] is True
    assert run_data["active_manipulation_arm"] == "right"
    assert run_data["stabilization_arm"] == "left"
    skills = {item["skill"]: item for item in run_data["skill_trace"]}
    if active_assembly_strategy() == "air_bimanual":
        assert skills["grasp_target_block"]["arm"] == "left"
        assert skills["grasp_block"]["arm"] == "right"
        assert skills["guarded_insert"]["arm"] == "right"
    else:
        assert skills["stabilize_target_block"]["arm"] == "left"
        assert skills["move_to_source_block"]["arm"] == "right"


def test_dual_arm_real_dry_run_runs():
    result = run_script(
        "run_dual_arm_stage4_demo.py",
        "--demo_task",
        "connect_red_to_blue_from_instruction",
        "--mode",
        "real",
        "--dry_run",
    )
    assert result.returncode == 0, result.stderr + result.stdout
    run_data = load_latest_run()
    assert run_data["mode"] == "real"
    assert run_data["dry_run"] is True
    assert run_data["result"]["task_success"] is True
