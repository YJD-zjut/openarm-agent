from __future__ import annotations

import subprocess


def run_control_command(arguments: list[str]) -> str:
    completed = subprocess.run(
        ["ros2", "control", *arguments],
        capture_output=True,
        text=True,
        timeout=10.0,
    )
    if completed.returncode != 0:
        details = (completed.stderr or completed.stdout).strip()
        raise RuntimeError(
            f"ros2 control {' '.join(arguments)} failed: {details}"
        )
    return completed.stdout


def ensure_controller_loaded(controller_name: str) -> None:
    controllers = run_control_command(["list_controllers"])
    if controller_name not in controllers:
        run_control_command(
            [
                "load_controller",
                controller_name,
                "--set-state",
                "inactive",
            ]
        )


def switch_controllers(deactivate: str, activate: str) -> None:
    run_control_command(
        [
            "switch_controllers",
            "--deactivate",
            deactivate,
            "--activate",
            activate,
            "--strict",
        ]
    )


def activate_controller(controller_name: str) -> None:
    controllers = run_control_command(["list_controllers"])
    for line in controllers.splitlines():
        if controller_name in line:
            if "active" in line and "inactive" not in line:
                return
            break
    run_control_command(
        [
            "switch_controllers",
            "--activate",
            controller_name,
            "--strict",
        ]
    )


def deactivate_controller(controller_name: str) -> None:
    run_control_command(
        [
            "switch_controllers",
            "--deactivate",
            controller_name,
            "--strict",
        ]
    )
