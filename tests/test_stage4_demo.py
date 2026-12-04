import json
from pathlib import Path
import subprocess
import sys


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


def test_stage4_instruction_parse_outputs_connect_plan():
    result = run_script(
        "run_vlm_instruction_parse.py",
        "--instruction",
        "把红色积木连接到蓝色积木上",
    )
    assert result.returncode == 0, result.stderr + result.stdout
    payload = json.loads(result.stdout)
    assert payload["vlm_goal_graph"]["task_type"] == "block_assembly"
    assert payload["validated_goal_graph"]["relations"][0]["relation"] == "on"
    assert payload["executable_skill_plan"][0]["skill"] == "detect_blocks"
    assert payload["executable_skill_plan"][-1]["skill"] == "verify_connection"


def test_stage4_mock_demo_runs_and_logs():
    result = run_script(
        "run_stage4_instruction_demo.py",
        "--demo_task",
        "connect_red_to_blue_from_instruction",
        "--mode",
        "mock",
    )
    assert result.returncode == 0, result.stderr + result.stdout
    run_data = load_latest_run()
    assert run_data["run_file_label"] == "stage4"
    assert run_data["task_instruction"] == "把红色积木连接到蓝色积木上"
    assert run_data["vlm_goal_graph"]["task_type"] == "block_assembly"
    assert run_data["validated_goal_graph"]["relations"]
    assert run_data["executable_skill_plan"]
    assert run_data["result"]["task_success"] is True


def test_stage4_real_dry_run_runs_and_records_skill_trace():
    result = run_script(
        "run_stage4_instruction_demo.py",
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
    assert len(run_data["skill_trace"]) >= 2
    first = run_data["skill_trace"][0]
    assert "control_result" in first
    assert "vision_result" in first
    assert "vlm_result" in first
    assert "final_success" in first
    assert "failure_type" in first
