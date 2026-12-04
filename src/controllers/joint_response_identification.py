from __future__ import annotations

from collections import defaultdict
from pathlib import Path
from typing import Any, Iterable


def analyze_breakaway_trials(
    payloads: Iterable[tuple[Path, dict[str, Any]]],
    *,
    detection_threshold_rad: float = 0.0003,
    jump_threshold_rad: float = 0.002,
) -> dict[str, Any]:
    grouped: dict[tuple[int, int], list[dict[str, Any]]] = defaultdict(list)
    source_files: list[str] = []
    arm_sides: set[str] = set()

    for source_path, payload in payloads:
        source_files.append(str(source_path))
        arm_sides.add(str(payload["arm_side"]))
        for trial in payload["trials"]:
            key = (int(trial["joint_index"]), int(trial["direction"]))
            grouped[key].append(trial)

    if len(arm_sides) != 1:
        raise ValueError("All breakaway logs must belong to the same arm")

    joints: dict[str, Any] = {}
    for (joint_index, direction), trials in sorted(grouped.items()):
        trials.sort(key=lambda trial: float(trial["command_amplitude_rad"]))
        detected = [
            trial
            for trial in trials
            if abs(float(trial["actual_joint_delta_rad"])) >= detection_threshold_rad
        ]
        direction_name = "positive" if direction > 0 else "negative"
        joint = joints.setdefault(str(joint_index), {"directions": {}})

        result: dict[str, Any] = {
            "status": "unresolved",
            "largest_tested_command_rad": float(trials[-1]["command_amplitude_rad"]),
            "largest_measured_delta_rad": max(
                abs(float(trial["actual_joint_delta_rad"])) for trial in trials
            ),
        }
        if detected:
            first = detected[0]
            measured = abs(float(first["actual_joint_delta_rad"]))
            commanded = float(first["command_amplitude_rad"])
            result.update(
                {
                    "status": (
                        "discontinuous_jump"
                        if measured >= jump_threshold_rad
                        else "quantized_small_response"
                    ),
                    "identified_breakaway_command_rad": commanded,
                    "measured_delta_at_breakaway_rad": measured,
                    "command_to_response_ratio": commanded / measured,
                }
            )
        joint["directions"][direction_name] = result

    statuses = [
        direction["status"]
        for joint in joints.values()
        for direction in joint["directions"].values()
    ]
    model_usable = bool(statuses) and all(
        status == "quantized_small_response" for status in statuses
    )
    return {
        "enabled": False,
        "arm_side": arm_sides.pop(),
        "source_logs": source_files,
        "detection_threshold_rad": detection_threshold_rad,
        "jump_threshold_rad": jump_threshold_rad,
        "model_usable_for_cartesian_servo": model_usable,
        "reason": (
            "All measured directions have bounded responses."
            if model_usable
            else "At least one measured direction is unresolved or discontinuous."
        ),
        "joints": joints,
    }
