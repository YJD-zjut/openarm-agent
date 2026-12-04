from pathlib import Path
import subprocess
import sys


def test_mock_demo_runs():
    repo = Path(__file__).resolve().parents[1]
    result = subprocess.run(
        [sys.executable, str(repo / "src" / "main.py"), "--instruction", "把红色方块放进蓝色盒子", "--mock"],
        cwd=repo,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr + result.stdout


def test_real_dry_run_runs():
    repo = Path(__file__).resolve().parents[1]
    result = subprocess.run(
        [sys.executable, str(repo / "src" / "main.py"), "--instruction", "把红色方块放进蓝色盒子", "--real"],
        cwd=repo,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr + result.stdout
