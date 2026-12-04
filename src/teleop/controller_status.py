from __future__ import annotations

import re


RIGHT_TRAJECTORY_CONTROLLERS = (
    "right_joint_trajectory_controller",
    "right_cartesian_servo_controller",
)
RIGHT_CONTROL_CANDIDATES = RIGHT_TRAJECTORY_CONTROLLERS + (
    "right_forward_position_controller",
    "right_forward_velocity_controller",
)


def _is_active(row: list[str]) -> bool:
    # Do not use substring matching: "inactive" contains "active".
    return "active" in row and "inactive" not in row


def find_active_right_controller(status: str) -> str:
    clean = re.sub(r"\x1b\[[0-?]*[ -/]*[@-~]", "", status)
    active: list[str] = []
    for name in RIGHT_CONTROL_CANDIDATES:
        rows = [line.split() for line in clean.splitlines() if line.strip().startswith(name)]
        if rows and _is_active(rows[0]):
            active.append(name)
    if len(active) != 1:
        raise RuntimeError(
            "expected exactly one active right-arm controller; "
            f"found {active or 'none'}"
        )
    return active[0]


def find_active_right_trajectory_controller(status: str) -> str:
    clean = re.sub(r"\x1b\[[0-?]*[ -/]*[@-~]", "", status)
    active: list[str] = []
    for name in RIGHT_TRAJECTORY_CONTROLLERS:
        rows = [line.split() for line in clean.splitlines() if line.strip().startswith(name)]
        if rows and _is_active(rows[0]):
            active.append(name)
    if len(active) != 1:
        raise RuntimeError(
            "expected exactly one active right-arm trajectory controller; "
            f"found {active or 'none'}"
        )
    return active[0]
