#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import math
import sys
import time
from pathlib import Path

import rclpy
import yaml
from moveit_msgs.action import MoveGroup
from moveit_msgs.msg import Constraints, JointConstraint, RobotState
from rclpy.action import ActionClient
from rclpy.node import Node


REPO_ROOT = Path(__file__).resolve().parents[1]


def load_points(path: Path) -> dict[str, list[float]]:
    payload = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    raw_points = payload.get("teaching_points", {}).get("points", {})
    points: dict[str, list[float]] = {}
    for name, spec in raw_points.items():
        joints = spec.get("joints_rad", {})
        if all(f"joint_{idx}" in joints for idx in range(1, 8)):
            points[name] = [float(joints[f"joint_{idx}"]) for idx in range(1, 8)]
    return points


class SegmentPlanChecker(Node):
    def __init__(
        self,
        arm_side: str,
        *,
        num_planning_attempts: int,
        allowed_planning_time: float,
        velocity_scale: float,
        acceleration_scale: float,
        goal_tolerance: float,
        plan_output: Path | None = None,
    ) -> None:
        super().__init__("teaching_point_segment_checker")
        self.arm_side = arm_side
        self.num_planning_attempts = int(num_planning_attempts)
        self.allowed_planning_time = float(allowed_planning_time)
        self.velocity_scale = float(velocity_scale)
        self.acceleration_scale = float(acceleration_scale)
        self.goal_tolerance = float(goal_tolerance)
        self.plan_output = plan_output
        self.group_name = f"{arm_side}_arm"
        self.joint_names = [f"openarm_{arm_side}_joint{idx}" for idx in range(1, 8)]
        self.client = ActionClient(self, MoveGroup, "/move_action")
        self.done = False
        self.success = False
        self.points = 0
        if not self.client.wait_for_server(timeout_sec=10.0):
            raise RuntimeError("MoveIt /move_action is not available")

    def check_segment(self, start: list[float], target: list[float], label: str) -> bool:
        self.done = False
        self.success = False
        self.points = 0
        goal = MoveGroup.Goal()
        goal.request.group_name = self.group_name
        state = RobotState()
        state.joint_state.name = list(self.joint_names)
        state.joint_state.position = [float(v) for v in start]
        state.is_diff = False
        goal.request.start_state = state
        constraints = Constraints()
        constraints.name = label
        for joint_name, position in zip(self.joint_names, target):
            c = JointConstraint()
            c.joint_name = joint_name
            c.position = float(position)
            c.tolerance_above = self.goal_tolerance
            c.tolerance_below = self.goal_tolerance
            c.weight = 1.0
            constraints.joint_constraints.append(c)
        goal.request.goal_constraints = [constraints]
        goal.request.num_planning_attempts = self.num_planning_attempts
        goal.request.allowed_planning_time = self.allowed_planning_time
        goal.request.max_velocity_scaling_factor = self.velocity_scale
        goal.request.max_acceleration_scaling_factor = self.acceleration_scale
        goal.planning_options.plan_only = True
        future = self.client.send_goal_async(goal)
        future.add_done_callback(self._on_goal_response)
        deadline = time.monotonic() + max(20.0, self.allowed_planning_time + 10.0)
        while rclpy.ok() and not self.done and time.monotonic() < deadline:
            rclpy.spin_once(self, timeout_sec=0.1)
        if not self.done:
            print(f"{label}: TIMEOUT")
            return False
        status = "OK" if self.success else "FAILED"
        max_delta = max(abs(a - b) for a, b in zip(start, target))
        print(f"{label}: {status} points={self.points} max_delta_deg={math.degrees(max_delta):.1f}")
        return self.success

    def _on_goal_response(self, future) -> None:
        goal_handle = future.result()
        if not goal_handle.accepted:
            self.done = True
            self.success = False
            return
        goal_handle.get_result_async().add_done_callback(self._on_result)

    def _on_result(self, future) -> None:
        result = future.result().result
        self.success = result.error_code.val == result.error_code.SUCCESS
        if self.success:
            trajectory = result.planned_trajectory.joint_trajectory
            self.points = len(trajectory.points)
            if self.plan_output is not None:
                self.plan_output.parent.mkdir(parents=True, exist_ok=True)
                self.plan_output.write_text(json.dumps({
                    "arm_side": self.arm_side,
                    "plan_only": True,
                    "joint_names": list(trajectory.joint_names),
                    "points": [{"positions_rad": list(point.positions),
                                "time_from_start_sec": float(point.time_from_start.sec)
                                + float(point.time_from_start.nanosec) * 1e-9}
                               for point in trajectory.points],
                }, indent=2) + "\n", encoding="utf-8")
        else:
            self.get_logger().error(f"MoveIt failed with error_code={result.error_code.val}")
        self.done = True


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Plan-only check between recorded teaching points.")
    parser.add_argument("--arm-side", choices=["right", "left"], default="right")
    parser.add_argument("--teaching-points", type=Path, default=REPO_ROOT / "config" / "teaching_points.yaml")
    parser.add_argument("--num-planning-attempts", type=int, default=30)
    parser.add_argument("--allowed-planning-time", type=float, default=15.0)
    parser.add_argument("--velocity-scale", type=float, default=0.10)
    parser.add_argument("--acceleration-scale", type=float, default=0.08)
    parser.add_argument("--goal-tolerance", type=float, default=0.04)
    parser.add_argument("--start-plan", type=Path, help="Use the final joint state of this plan as the start")
    parser.add_argument("--target-plan", type=Path, help="Use the final joint state of this plan as the target")
    parser.add_argument("--start-joints", type=float, nargs=7, help="Explicit start joint state in radians")
    parser.add_argument("--target-joints", type=float, nargs=7, help="Explicit target joint state in radians")
    parser.add_argument("--plan-output", type=Path, help="Save the plan-only joint trajectory")
    parser.add_argument(
        "--segments",
        nargs="+",
        default=[
            "observe:clearance_high",
            "clearance_high:pregrasp_high",
            "pregrasp_high:pregrasp",
            "pregrasp:grasp",
            "grasp:lift",
        ],
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    if bool(args.start_plan) != bool(args.target_plan):
        raise ValueError("--start-plan and --target-plan must be supplied together")
    if bool(args.start_joints) != bool(args.target_joints):
        raise ValueError("--start-joints and --target-joints must be supplied together")
    if args.start_plan and args.start_joints:
        raise ValueError("Select either saved plans or explicit joint states")
    if args.start_joints:
        rclpy.init()
        node = SegmentPlanChecker(
            args.arm_side, num_planning_attempts=args.num_planning_attempts,
            allowed_planning_time=args.allowed_planning_time,
            velocity_scale=args.velocity_scale, acceleration_scale=args.acceleration_scale,
            goal_tolerance=args.goal_tolerance, plan_output=args.plan_output,
        )
        try:
            return 0 if node.check_segment(args.start_joints, args.target_joints, "explicit_joint_segment") else 1
        finally:
            node.destroy_node()
            rclpy.shutdown()
    if args.start_plan:
        start_payload = json.loads(args.start_plan.read_text(encoding="utf-8"))
        target_payload = json.loads(args.target_plan.read_text(encoding="utf-8"))
        expected = [f"openarm_{args.arm_side}_joint{idx}" for idx in range(1, 8)]
        if start_payload["joint_names"] != expected or target_payload["joint_names"] != expected:
            raise ValueError("plan joint names do not match the selected arm")
        start = start_payload["points"][-1]["positions_rad"]
        target = target_payload["points"][-1]["positions_rad"]
        rclpy.init()
        node = SegmentPlanChecker(
            args.arm_side, num_planning_attempts=args.num_planning_attempts,
            allowed_planning_time=args.allowed_planning_time,
            velocity_scale=args.velocity_scale, acceleration_scale=args.acceleration_scale,
            goal_tolerance=args.goal_tolerance, plan_output=args.plan_output,
        )
        try:
            return 0 if node.check_segment(start, target, "saved_plan_to_saved_plan") else 1
        finally:
            node.destroy_node()
            rclpy.shutdown()
    points = load_points(args.teaching_points)
    missing = []
    for segment in args.segments:
        start, target = segment.split(":", 1)
        if start not in points:
            missing.append(start)
        if target not in points:
            missing.append(target)
    if missing:
        print(f"Missing teaching points: {sorted(set(missing))}")
        return 1

    rclpy.init()
    node = SegmentPlanChecker(
        args.arm_side,
        num_planning_attempts=args.num_planning_attempts,
        allowed_planning_time=args.allowed_planning_time,
        velocity_scale=args.velocity_scale,
        acceleration_scale=args.acceleration_scale,
        goal_tolerance=args.goal_tolerance,
    )
    try:
        ok_all = True
        for segment in args.segments:
            start, target = segment.split(":", 1)
            ok = node.check_segment(points[start], points[target], segment)
            ok_all = ok_all and ok
        return 0 if ok_all else 1
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == "__main__":
    raise SystemExit(main())
