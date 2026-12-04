#!/usr/bin/env python3
from __future__ import annotations

import argparse
import math
import sys
import time

import rclpy
import tf2_ros
from builtin_interfaces.msg import Duration
from control_msgs.action import FollowJointTrajectory
from control_msgs.msg import JointTolerance
from geometry_msgs.msg import Pose
from moveit_msgs.msg import RobotState
from moveit_msgs.srv import GetCartesianPath
from rclpy.action import ActionClient
from rclpy.node import Node


class VerticalCartesianMove(Node):
    def __init__(
        self,
        arm_side: str,
        frame_id: str,
        target_link: str,
        target_z: float | None,
        dz: float | None,
        max_step: float,
        jump_threshold: float,
        min_fraction: float,
        speed: float,
        direction: str | None,
        execute: bool,
    ) -> None:
        super().__init__("move_tcp_vertical_cartesian")
        self.arm_side = arm_side
        self.group_name = f"{arm_side}_arm"
        self.frame_id = frame_id
        self.target_link = target_link
        self.target_z = target_z
        self.resolved_target_z: float | None = None
        self.resolved_target_xyz: tuple[float, float, float] | None = None
        self.dz = dz
        self.max_step = max_step
        self.jump_threshold = jump_threshold
        self.min_fraction = min_fraction
        self.speed = speed
        self.direction = direction
        self.execute = execute
        self.done = False
        self.success = False

        self.tf_buffer = tf2_ros.Buffer()
        self.tf_listener = tf2_ros.TransformListener(self.tf_buffer, self)
        self.cartesian_client = self.create_client(GetCartesianPath, "/compute_cartesian_path")
        self.trajectory_client = ActionClient(
            self,
            FollowJointTrajectory,
            f"/{arm_side}_joint_trajectory_controller/follow_joint_trajectory",
        )

    def run(self) -> bool:
        if not self.cartesian_client.wait_for_service(timeout_sec=10.0):
            raise RuntimeError("Cannot connect to /compute_cartesian_path. Is move_group running?")
        if self.execute and not self.trajectory_client.wait_for_server(timeout_sec=10.0):
            raise RuntimeError(
                f"Cannot connect to /{self.arm_side}_joint_trajectory_controller/follow_joint_trajectory."
            )

        current_pose = self.lookup_current_pose()
        goal_pose = Pose()
        goal_pose.position.x = current_pose.position.x
        goal_pose.position.y = current_pose.position.y
        goal_pose.position.z = self.resolve_target_z(current_pose.position.z)
        self.resolved_target_z = float(goal_pose.position.z)
        self.resolved_target_xyz = (
            float(goal_pose.position.x),
            float(goal_pose.position.y),
            float(goal_pose.position.z),
        )
        goal_pose.orientation = current_pose.orientation
        dz_resolved = goal_pose.position.z - current_pose.position.z
        if self.direction == "up" and dz_resolved <= 0.0:
            raise RuntimeError(f"Refusing to execute: --direction up but resolved dz={dz_resolved:.4f}")
        if self.direction == "down" and dz_resolved >= 0.0:
            raise RuntimeError(f"Refusing to execute: --direction down but resolved dz={dz_resolved:.4f}")

        self.get_logger().info(
            "Cartesian vertical target: "
            f"x={goal_pose.position.x:.3f}, y={goal_pose.position.y:.3f}, "
            f"current_z={current_pose.position.z:.3f}, target_z={goal_pose.position.z:.3f}, "
            f"dz={dz_resolved:+.4f}, frame={self.frame_id}, link={self.target_link}"
        )

        request = GetCartesianPath.Request()
        request.header.frame_id = self.frame_id
        request.header.stamp = self.get_clock().now().to_msg()
        request.start_state = RobotState()
        request.start_state.is_diff = True
        request.group_name = self.group_name
        request.link_name = self.target_link
        request.waypoints = [goal_pose]
        request.max_step = self.max_step
        request.jump_threshold = self.jump_threshold
        request.avoid_collisions = True

        future = self.cartesian_client.call_async(request)
        rclpy.spin_until_future_complete(self, future, timeout_sec=15.0)
        if not future.done() or future.result() is None:
            self.get_logger().error("Timed out waiting for /compute_cartesian_path")
            return False

        response = future.result()
        points = response.solution.joint_trajectory.points
        self.get_logger().info(
            f"Cartesian path fraction={response.fraction:.3f}, "
            f"error_code={response.error_code.val}, points={len(points)}"
        )
        if response.fraction < self.min_fraction or not points:
            self.get_logger().error(
                f"Cartesian path incomplete: fraction={response.fraction:.3f} < {self.min_fraction:.3f}"
            )
            return False

        self.time_parameterize(response.solution.joint_trajectory)
        if not self.execute:
            self.get_logger().info("Plan-only: Cartesian vertical path is valid, not executing.")
            return True

        goal = FollowJointTrajectory.Goal()
        goal.trajectory = response.solution.joint_trajectory
        goal.goal_time_tolerance = Duration(sec=24, nanosec=0)
        for joint_name in goal.trajectory.joint_names:
            goal.goal_tolerance.append(
                JointTolerance(name=joint_name, position=0.06, velocity=0.08, acceleration=0.0)
            )
        self.get_logger().info(
            f"Executing Cartesian vertical joint trajectory via "
            f"/{self.arm_side}_joint_trajectory_controller/follow_joint_trajectory"
        )
        future = self.trajectory_client.send_goal_async(goal)
        future.add_done_callback(self.on_execute_goal)
        while rclpy.ok() and not self.done:
            rclpy.spin_once(self, timeout_sec=0.1)
        return self.success

    def lookup_current_pose(self) -> Pose:
        deadline = time.monotonic() + 3.0
        while rclpy.ok() and time.monotonic() < deadline:
            rclpy.spin_once(self, timeout_sec=0.05)
            try:
                transform = self.tf_buffer.lookup_transform(
                    self.frame_id,
                    self.target_link,
                    rclpy.time.Time(),
                    timeout=rclpy.duration.Duration(seconds=0.1),
                )
                pose = Pose()
                pose.position.x = transform.transform.translation.x
                pose.position.y = transform.transform.translation.y
                pose.position.z = transform.transform.translation.z
                pose.orientation = transform.transform.rotation
                return pose
            except Exception:
                pass
        raise RuntimeError(f"Cannot read TF from {self.frame_id} to {self.target_link}")

    def resolve_target_z(self, current_z: float) -> float:
        if self.target_z is not None:
            return float(self.target_z)
        if self.dz is not None:
            return current_z + float(self.dz)
        raise ValueError("Provide either --target-z or --dz")

    def time_parameterize(self, trajectory) -> None:
        points = trajectory.points
        if not points:
            return
        cumulative = 0.25
        previous = points[0].positions
        points[0].time_from_start = Duration(sec=0, nanosec=250_000_000)
        for point in points[1:]:
            max_delta = max(abs(a - b) for a, b in zip(previous, point.positions))
            cumulative += max(0.12, max_delta / max(self.speed, 1e-3))
            sec = int(math.floor(cumulative))
            point.time_from_start = Duration(sec=sec, nanosec=int((cumulative - sec) * 1e9))
            previous = point.positions
        final = points[-1]
        hold = type(final)()
        hold.positions = list(final.positions)
        hold.velocities = [0.0] * len(final.positions)
        hold.accelerations = []
        hold.effort = []
        hold_at = cumulative + 4.0
        sec = int(math.floor(hold_at))
        hold.time_from_start = Duration(sec=sec, nanosec=int((hold_at - sec) * 1e9))
        points.append(hold)
        self.get_logger().info(f"Appended 4.0s final hold point at {hold_at:.2f}s")

    def on_execute_goal(self, future) -> None:
        goal_handle = future.result()
        if not goal_handle.accepted:
            self.get_logger().error("ExecuteTrajectory goal rejected")
            self.done = True
            self.success = False
            return
        goal_handle.get_result_async().add_done_callback(self.on_execute_result)

    def on_execute_result(self, future) -> None:
        result = future.result().result
        controller_success = result.error_code == result.SUCCESSFUL
        if not controller_success:
            self.get_logger().error(
                f"FollowJointTrajectory failed: error_code={result.error_code}, "
                f"error_string={result.error_string}"
            )
            self.success = False
            self.done = True
            return
        self.success = self.verify_target_pose()
        if self.success:
            self.get_logger().info("FollowJointTrajectory succeeded and TCP pose verified")
        else:
            self.get_logger().error("FollowJointTrajectory reported success, but TCP pose verification failed")
        self.done = True

    def verify_target_pose(self) -> bool:
        if self.resolved_target_xyz is None:
            return False
        try:
            actual_pose = self.lookup_current_pose()
        except Exception as exc:
            self.get_logger().error(f"Cannot verify TCP pose after execution: {exc}")
            return False
        target_x, target_y, target_z = self.resolved_target_xyz
        actual_x = float(actual_pose.position.x)
        actual_y = float(actual_pose.position.y)
        actual_z = float(actual_pose.position.z)
        dx = actual_x - target_x
        dy = actual_y - target_y
        dz = actual_z - target_z
        position_error = math.sqrt(dx * dx + dy * dy + dz * dz)
        self.get_logger().info(
            "TCP pose verification: "
            f"target=({target_x:.4f}, {target_y:.4f}, {target_z:.4f}), "
            f"actual=({actual_x:.4f}, {actual_y:.4f}, {actual_z:.4f}), "
            f"error={position_error:.4f}m"
        )
        return position_error <= 0.015


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Move TCP vertically with a Cartesian path while preserving orientation.")
    parser.add_argument("--arm-side", choices=["left", "right"], default="right")
    parser.add_argument("--frame-id", default="openarm_body_link0")
    parser.add_argument("--target-link", default=None)
    parser.add_argument("--target-z", type=float, default=None)
    parser.add_argument("--dz", type=float, default=None, help="Relative z motion in meters, e.g. -0.02.")
    parser.add_argument("--max-step", type=float, default=0.005)
    parser.add_argument("--jump-threshold", type=float, default=2.0)
    parser.add_argument("--min-fraction", type=float, default=0.99)
    parser.add_argument("--speed", type=float, default=0.20, help="Approx joint speed for timestamping, rad/s.")
    parser.add_argument("--direction", choices=["up", "down"], default=None)
    parser.add_argument("--execute", action="store_true")
    parser.add_argument(
        "--allow-execute",
        action="store_true",
        help="Required together with --execute. This script is experimental; prefer plan-only unless debugging.",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    target_link = args.target_link or f"openarm_{args.arm_side}_hand_tcp"
    if args.target_z is None and args.dz is None:
        print("Provide either --target-z or --dz", file=sys.stderr)
        return 2
    if args.execute and not args.allow_execute:
        print(
            "Refusing to execute: move_tcp_vertical_cartesian.py execution is disabled by default. "
            "Use --allow-execute only after validating on the real robot.",
            file=sys.stderr,
        )
        return 2
    rclpy.init()
    node = VerticalCartesianMove(
        arm_side=args.arm_side,
        frame_id=args.frame_id,
        target_link=target_link,
        target_z=args.target_z,
        dz=args.dz,
        max_step=args.max_step,
        jump_threshold=args.jump_threshold,
        min_fraction=args.min_fraction,
        speed=args.speed,
        direction=args.direction,
        execute=args.execute,
    )
    try:
        return 0 if node.run() else 1
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == "__main__":
    raise SystemExit(main())
