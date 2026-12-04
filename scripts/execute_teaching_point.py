#!/usr/bin/env python3
from __future__ import annotations

import argparse
import copy
import math
import time
from pathlib import Path

import rclpy
import yaml
from builtin_interfaces.msg import Duration
from control_msgs.action import FollowJointTrajectory
from control_msgs.msg import JointTolerance
from moveit_msgs.action import MoveGroup
from moveit_msgs.msg import Constraints, JointConstraint, RobotState
from rclpy.action import ActionClient
from rclpy.node import Node
from sensor_msgs.msg import JointState
from trajectory_msgs.msg import JointTrajectoryPoint


REPO_ROOT = Path(__file__).resolve().parents[1]


def load_point(path: Path, name: str) -> list[float]:
    payload = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    spec = payload.get("teaching_points", {}).get("points", {}).get(name)
    if not spec:
        raise KeyError(f"Teaching point not found: {name}")
    joints = spec.get("joints_rad", {})
    return [float(joints[f"joint_{idx}"]) for idx in range(1, 8)]


def duration_to_sec(duration_msg) -> float:
    return float(duration_msg.sec) + float(duration_msg.nanosec) * 1e-9


def set_duration(duration_msg, seconds: float) -> None:
    seconds = max(0.0, float(seconds))
    whole = int(seconds)
    duration_msg.sec = whole
    duration_msg.nanosec = int(round((seconds - whole) * 1e9))
    if duration_msg.nanosec >= 1_000_000_000:
        duration_msg.sec += 1
        duration_msg.nanosec -= 1_000_000_000


class TeachingPointExecutor(Node):
    def __init__(
        self,
        arm_side: str,
        target: list[float],
        execute: bool,
        duration: float,
        start_hold: float,
        num_planning_attempts: int,
        allowed_planning_time: float,
        velocity_scale: float,
        acceleration_scale: float,
        goal_tolerance: float,
    ) -> None:
        super().__init__("teaching_point_executor")
        self.arm_side = arm_side
        self.group_name = f"{arm_side}_arm"
        self.joint_names = [f"openarm_{arm_side}_joint{idx}" for idx in range(1, 8)]
        self.target = [float(v) for v in target]
        self.execute = execute
        self.duration = float(duration)
        self.start_hold = max(0.0, float(start_hold))
        self.num_planning_attempts = int(num_planning_attempts)
        self.allowed_planning_time = float(allowed_planning_time)
        self.velocity_scale = float(velocity_scale)
        self.acceleration_scale = float(acceleration_scale)
        self.goal_tolerance = float(goal_tolerance)
        self.current: list[float] | None = None
        self.done = False
        self.success = False
        self.planned_trajectory = None
        self.executed_target: list[float] | None = None
        self.create_subscription(JointState, "/joint_states", self._on_joint_state, 10)
        self.move_group_client = ActionClient(self, MoveGroup, "/move_action")
        self.trajectory_client = ActionClient(
            self,
            FollowJointTrajectory,
            f"/{arm_side}_joint_trajectory_controller/follow_joint_trajectory",
        )
        if not self.move_group_client.wait_for_server(timeout_sec=10.0):
            raise RuntimeError("MoveIt /move_action is not available")
        if execute and not self.trajectory_client.wait_for_server(timeout_sec=10.0):
            raise RuntimeError("Trajectory controller action is not available")

    def _on_joint_state(self, msg: JointState) -> None:
        values = []
        for name in self.joint_names:
            try:
                values.append(float(msg.position[msg.name.index(name)]))
            except ValueError:
                return
        self.current = values

    def wait_for_current(self, timeout_sec: float = 3.0) -> list[float]:
        deadline = time.monotonic() + timeout_sec
        while rclpy.ok() and time.monotonic() < deadline:
            rclpy.spin_once(self, timeout_sec=0.1)
            if self.current is not None:
                return list(self.current)
        raise RuntimeError("Timed out waiting for /joint_states")

    def plan(self) -> None:
        current = self.wait_for_current()
        print("Current deg:", [round(math.degrees(v), 1) for v in current])
        print("Target deg :", [round(math.degrees(v), 1) for v in self.target])
        print(f"Max delta  : {math.degrees(max(abs(a - b) for a, b in zip(current, self.target))):.1f} deg")
        goal = MoveGroup.Goal()
        goal.request.group_name = self.group_name
        state = RobotState()
        state.joint_state.name = list(self.joint_names)
        state.joint_state.position = current
        state.is_diff = False
        goal.request.start_state = state
        constraints = Constraints()
        constraints.name = "execute_teaching_point"
        for joint_name, position in zip(self.joint_names, self.target):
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
        future = self.move_group_client.send_goal_async(goal)
        future.add_done_callback(self._on_plan_goal_response)

    def _on_plan_goal_response(self, future) -> None:
        goal_handle = future.result()
        if not goal_handle.accepted:
            self.get_logger().error("MoveIt plan goal rejected")
            self.done = True
            self.success = False
            return
        goal_handle.get_result_async().add_done_callback(self._on_plan_result)

    def _on_plan_result(self, future) -> None:
        result = future.result().result
        if result.error_code.val != result.error_code.SUCCESS:
            self.get_logger().error(f"MoveIt plan failed: error_code={result.error_code.val}")
            self.done = True
            self.success = False
            return
        self.planned_trajectory = result.planned_trajectory
        points = self.planned_trajectory.joint_trajectory.points
        self.get_logger().info(f"MoveIt plan succeeded with {len(points)} points")
        if not self.execute:
            self.success = True
            self.done = True
            return
        self.execute_planned()

    def execute_planned(self) -> None:
        points = self.planned_trajectory.joint_trajectory.points
        if not points:
            self.get_logger().error("Planned trajectory has no points")
            self.done = True
            self.success = False
            return
        trajectory = copy.deepcopy(self.planned_trajectory.joint_trajectory)
        points = trajectory.points
        original = duration_to_sec(points[-1].time_from_start)
        target_duration = max(self.duration, original)
        if original <= 1e-6:
            step = target_duration / max(1, len(points))
            for idx, point in enumerate(points, start=1):
                set_duration(point.time_from_start, idx * step)
        elif target_duration > original:
            scale = target_duration / original
            for point in points:
                set_duration(point.time_from_start, duration_to_sec(point.time_from_start) * scale)
                point.velocities = []
                point.accelerations = []
                point.effort = []
            self.get_logger().info(f"Retimed trajectory from {original:.2f}s to {target_duration:.2f}s")
        self.prepend_current_hold(trajectory)
        goal = FollowJointTrajectory.Goal()
        goal.trajectory = trajectory
        goal.goal_time_tolerance = Duration(sec=6, nanosec=0)
        for joint_name in self.joint_names:
            goal.goal_tolerance.append(JointTolerance(name=joint_name, position=0.18, velocity=0.08))
        self.executed_target = [float(v) for v in self.target]
        future = self.trajectory_client.send_goal_async(goal)
        future.add_done_callback(self._on_execute_goal_response)

    def prepend_current_hold(self, trajectory) -> None:
        if self.start_hold <= 1e-6:
            return
        entry_time = min(0.6, max(0.25, self.start_hold * 0.4))
        fresh_current = self.wait_for_current(timeout_sec=2.0)
        by_name = dict(zip(self.joint_names, fresh_current))
        start_positions = [by_name[name] for name in trajectory.joint_names]
        first_positions = list(trajectory.points[0].positions)
        first_delta = max(abs(a - b) for a, b in zip(start_positions, first_positions))

        for point in trajectory.points:
            set_duration(point.time_from_start, duration_to_sec(point.time_from_start) + self.start_hold + entry_time)

        start_point = JointTrajectoryPoint()
        start_point.positions = start_positions
        start_point.velocities = [0.0] * len(start_positions)
        start_point.accelerations = [0.0] * len(start_positions)
        set_duration(start_point.time_from_start, entry_time)

        hold_point = JointTrajectoryPoint()
        hold_point.positions = start_positions
        hold_point.velocities = [0.0] * len(start_positions)
        hold_point.accelerations = [0.0] * len(start_positions)
        set_duration(hold_point.time_from_start, self.start_hold)

        trajectory.points.insert(0, hold_point)
        trajectory.points.insert(0, start_point)
        self.get_logger().info(
            f"Prepended current-state hold ({self.start_hold:.2f}s); "
            f"fresh-current to first-plan max delta={math.degrees(first_delta):.2f} deg"
        )

    def _on_execute_goal_response(self, future) -> None:
        goal_handle = future.result()
        if not goal_handle.accepted:
            self.get_logger().error("Trajectory goal rejected")
            self.done = True
            self.success = False
            return
        goal_handle.get_result_async().add_done_callback(self._on_execute_result)

    def _on_execute_result(self, future) -> None:
        result = future.result().result
        self.success = result.error_code == result.SUCCESSFUL
        if not self.success:
            self.get_logger().error(
                f"FollowJointTrajectory failed: error_code={result.error_code}, error_string={result.error_string}"
            )
        else:
            self.get_logger().info("FollowJointTrajectory succeeded")
        self.done = True

    def wait_for_target_settle(self, timeout_sec: float = 3.0, tolerance: float = 0.10) -> None:
        if not self.execute or self.executed_target is None:
            return
        deadline = time.monotonic() + timeout_sec
        best_error = None
        while rclpy.ok() and time.monotonic() < deadline:
            current = self.wait_for_current(timeout_sec=0.5)
            max_error = max(abs(a - b) for a, b in zip(current, self.executed_target))
            best_error = max_error if best_error is None else min(best_error, max_error)
            if max_error <= tolerance:
                self.get_logger().info(f"Settled within {math.degrees(max_error):.2f} deg")
                return
            rclpy.spin_once(self, timeout_sec=0.1)
        if best_error is not None:
            self.get_logger().warn(
                f"Did not settle within {math.degrees(tolerance):.1f} deg; "
                f"best max error {math.degrees(best_error):.1f} deg"
            )


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Plan/check/execute current pose to a teaching point.")
    parser.add_argument("--arm-side", choices=["right", "left"], default="right")
    parser.add_argument("--point-name", required=True)
    parser.add_argument("--teaching-points", type=Path, default=REPO_ROOT / "config" / "teaching_points.yaml")
    parser.add_argument("--execute", action="store_true")
    parser.add_argument("--duration", type=float, default=10.0)
    parser.add_argument("--num-planning-attempts", type=int, default=30)
    parser.add_argument("--allowed-planning-time", type=float, default=15.0)
    parser.add_argument("--velocity-scale", type=float, default=0.10)
    parser.add_argument("--acceleration-scale", type=float, default=0.08)
    parser.add_argument("--goal-tolerance", type=float, default=0.04)
    parser.add_argument(
        "--start-hold",
        type=float,
        default=2.0,
        help="Hold the fresh current joint state at trajectory start before moving.",
    )
    parser.add_argument("--settle-time", type=float, default=2.0)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    target = load_point(args.teaching_points, args.point_name)
    rclpy.init()
    node = TeachingPointExecutor(
        args.arm_side,
        target,
        args.execute,
        args.duration,
        args.start_hold,
        args.num_planning_attempts,
        args.allowed_planning_time,
        args.velocity_scale,
        args.acceleration_scale,
        args.goal_tolerance,
    )
    try:
        node.plan()
        deadline = time.monotonic() + args.duration + 30.0
        while rclpy.ok() and not node.done and time.monotonic() < deadline:
            rclpy.spin_once(node, timeout_sec=0.1)
        if not node.done:
            print("Timed out waiting for result")
            return 1
        if node.success:
            node.wait_for_target_settle(timeout_sec=args.settle_time)
        return 0 if node.success else 1
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == "__main__":
    raise SystemExit(main())
