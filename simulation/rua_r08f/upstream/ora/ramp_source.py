"""Extracted from Fast-RUA/ORA ccd1801ebec262ad5764af163519c14260c943a4.
Copyright 2026 ORA contributors. Apache-2.0. See LICENSE, NOTICE, README.

Modified file for the EvoRUA isolated Panda simulation. Grouped original
gripper source and its three direct SDK adapters here, with local imports,
Panda's 2 ms PHYSICS_STEP_S and the upstream SDK_GRIPPER_LEAD_M reference.
No environment startup, session executor, or backend access.
"""
from __future__ import annotations
from typing import Any, Mapping
import numpy as np

PHYSICS_STEP_S = 0.002
SDK_GRIPPER_LEAD_M = 0.0108


# ora/environment/backends/robodojo/common.py L283-286
def physical_gripper(robot: Any, opening: float) -> list[float]:
    low, high = robot.gripper_scale
    value = low + (opening if robot.gripper_move["sign"] == 1 else 1 - opening) * (high - low)
    return [value, value * robot.gripper_move["mimic"][1] + robot.gripper_move["mimic"][2]]

# ora/environment/backends/robodojo/trajectory.py L142-144
def gripper_key(session: Any, arm: str) -> str:
    manager = session.environment.robot_manager
    return manager.process_name(session.robots[arm].gripper_name)

# ora/environment/backends/robodojo/trajectory.py L147-156
def held_gripper_targets(session: Any, arms: Any, fingers: Mapping[str, float]) -> dict[str, float]:
    """The primary-finger drive target the plant still applies to each named jaw (the measured finger if none)."""
    retained = session.environment.robot_manager.control_manager.prev_control[0]
    result = {}
    for arm in arms:
        entry = retained.get(gripper_key(session, arm))
        position = entry.get("position") if isinstance(entry, Mapping) else None
        result[arm] = (float(position[0]) if position is not None and len(position) and np.isfinite(position[0])
                       else float(fingers[arm]))
    return result

# ora/environment/backends/robodojo/gripper_ramp.py L55-56
def _directive(opening: Any) -> float:
    return 1.0 if opening == "open" else 0.0 if opening == "close" else float(opening)

# ora/environment/backends/robodojo/gripper_ramp.py L59-140
class GripperRampSource:
    """Per-physics-step drive targets of the named jaws (``arm_settle`` ticks name none)."""

    def __init__(self, session: Any, targets: Mapping[str, Mapping[str, Any]], before: Mapping[str, Any]) -> None:
        self.robots = {arm: session.robots[arm] for arm in targets}
        self.keys = {arm: gripper_key(session, arm) for arm in targets}
        self.goal = {arm: float(physical_gripper(self.robots[arm], _directive(target["opening"]))[0])
                     for arm, target in targets.items()}
        span = {arm: float(robot.gripper_scale[1] - robot.gripper_scale[0]) for arm, robot in self.robots.items()}
        self.step = {arm: (None if target["rate_per_s"] is None
                           else float(target["rate_per_s"]) * span[arm] * PHYSICS_STEP_S)
                     for arm, target in targets.items()}
        self.lead = {arm: float(target["max_lead_m"] or SDK_GRIPPER_LEAD_M) for arm, target in targets.items()}
        # The lead once the first finger has stopped, and the finger travel (metres) one still native action stays below.
        self.hold_lead = {arm: (None if target.get("hold_lead_m") is None else float(target["hold_lead_m"]))
                          for arm, target in targets.items()}
        self.still_m = {arm: float(target["end"]["stall_still_step"]) * span[arm] for arm, target in targets.items()}
        self.holding = {arm: False for arm in targets}
        self.fingers = {arm: float(before[arm]["gripper_finger_qpos"][0]) for arm in targets}
        self.tick_start = dict(self.fingers)
        # The ramp starts from the drive target the plant still applies (a held
        # squeeze stays a squeeze), never from the measured finger.
        self.commanded = held_gripper_targets(session, targets, self.fingers)
        self.joints = {arm: np.asarray(before[arm]["arm_joint_qpos"], dtype=float) for arm in targets}
        self.previous_joints = dict(self.joints)
        self.mode = "gripper"
        self.lead_limited = {arm: False for arm in targets}

    def lead_of(self, arm: str) -> float:
        """The lead this physics step allows: ``hold_lead_m`` once the jaw's first finger has stopped."""
        return self.hold_lead[arm] if self.holding[arm] else self.lead[arm]

    def request(self, index: int) -> dict[str, Any]:
        if self.mode == "arm_settle":
            return {}
        if index == 0:
            self.tick_start = dict(self.fingers)
        result = {}
        for arm, robot in self.robots.items():
            previous, goal, step = self.commanded[arm], self.goal[arm], self.step[arm]
            value = goal if step is None else previous + float(np.clip(goal - previous, -step, step))
            lead = self.lead_of(arm)
            limited = float(np.clip(value, self.fingers[arm] - lead, self.fingers[arm] + lead))
            self.lead_limited[arm] = abs(limited - value) > 1e-12
            if step is not None:
                # A held target beyond the lead (a legacy close's squeeze) comes back at the rate, not in one step.
                limited = previous + float(np.clip(limited - previous, -step, step))
            value = float(np.clip(limited, *robot.gripper_scale))
            self.commanded[arm] = value
            mimic = robot.gripper_move["mimic"]
            result[self.keys[arm]] = {"position": [value, value * mimic[1] + mimic[2]]}
        return result

    def observe(self, index: int, measured: Mapping[str, Any]) -> None:
        self.previous_joints = dict(self.joints)
        for arm in self.robots:
            self.fingers[arm] = float(measured[arm]["gripper_finger_qpos"][0])
            self.joints[arm] = np.asarray(measured[arm]["arm_joint_qpos"], dtype=float)
            if (index == 9 and self.mode == "gripper" and self.hold_lead[arm] is not None and not self.holding[arm]
                    and abs(self.fingers[arm] - self.tick_start[arm]) < self.still_m[arm]):
                self.holding[arm] = True

    def arm_speed(self) -> float:
        return max(float(np.max(np.abs(self.joints[arm] - self.previous_joints[arm]))) / PHYSICS_STEP_S
                   for arm in self.robots)

    def _holding(self) -> dict[str, Any]:
        """The arms that have a hold lead and whether each now runs at it (nothing without one: v1's bytes)."""
        return {arm: self.holding[arm] for arm in self.robots if self.hold_lead[arm] is not None}

    def annotation(self) -> dict[str, Any]:
        holding = self._holding()
        return {"gripper_ramp": {"mode": self.mode,
                                 "commanded_primary_m": {arm: round(value, 7) for arm, value in self.commanded.items()},
                                 "lead_limited": dict(self.lead_limited), **({"holding": holding} if holding else {})}}

    def tick_record(self) -> dict[str, Any]:
        holding = self._holding()
        return {"gripper_ramp": {"mode": self.mode,
                                 "commanded_primary_m": {arm: round(value, 7) for arm, value in self.commanded.items()},
                                 "arm_joint_speed_rad_s": round(self.arm_speed(), 6),
                                 **({"holding": holding} if holding else {})}}
