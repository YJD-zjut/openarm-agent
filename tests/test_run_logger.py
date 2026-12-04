import json
from pathlib import Path
import subprocess
import sys


def run_main(*args):
    repo = Path(__file__).resolve().parents[1]
    return subprocess.run(
        [sys.executable, str(repo / "src" / "main.py"), *args],
        cwd=repo,
        capture_output=True,
        text=True,
        check=False,
    )


def load_latest_run():
    repo = Path(__file__).resolve().parents[1]
    latest = repo / "logs" / "latest_run.json"
    assert latest.exists(), "latest_run.json was not created"
    return json.loads(latest.read_text(encoding="utf-8"))


def test_mock_demo_generates_latest_run_log():
    repo = Path(__file__).resolve().parents[1]
    latest = repo / "logs" / "latest_run.json"
    if latest.exists():
        latest.unlink()

    result = run_main("--demo_task", "put_red_block_into_blue_box", "--mode", "mock")
    assert result.returncode == 0, result.stderr + result.stdout

    run_data = load_latest_run()
    assert run_data["parsed_task"]["task_type"] == "put_object_into_container"
    assert run_data["skill_plan"]
    assert run_data["skill_trace"]
    assert "result" in run_data


def test_fail_at_grasp_object_records_failure():
    result = run_main(
        "--demo_task",
        "put_red_block_into_blue_box",
        "--mode",
        "mock",
        "--fail_at",
        "grasp_object",
    )
    assert result.returncode == 1, result.stderr + result.stdout

    run_data = load_latest_run()
    assert run_data["result"]["failed_skill"] == "grasp_object"
    assert run_data["result"]["failure_type"] == "injected_failure"


def test_skill_trace_items_have_status_and_duration():
    result = run_main("--demo_task", "put_red_block_into_blue_box", "--mode", "mock")
    assert result.returncode == 0, result.stderr + result.stdout

    run_data = load_latest_run()
    assert "timestamp_unix" in run_data
    for item in run_data["skill_trace"]:
        assert "status" in item
        assert "duration_sec" in item
        assert item["duration_sec"] is not None
        assert "start_time_unix" in item
        assert "end_time_unix" in item
