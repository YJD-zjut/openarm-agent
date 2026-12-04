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
from sensor_msgs.msg import JointState


class CartesianDeltaMove(Node):
    def __init__(self, args: argparse.Namespace):
        super().__init__("move_tcp_cartesian_delta")
        self.args = args
        self.arm_side = args.arm_side
        self.group_name = f"{args.arm_side}_arm"
        self.target_link = args.target_link or f"openarm_{args.arm_side}_hand_tcp"
        self.frame_id = args.frame_id
        self.done = False
        self.success = False
        self.state_received = 0.0
        self.stationary = False
        self.target_orientation = None
        self.create_subscription(JointState, '/joint_states', self.on_state, 10)
        self.resolved_target_xyz: tuple[float, float, float] | None = None
        self.tf_buffer = tf2_ros.Buffer()
        self.tf_listener = tf2_ros.TransformListener(self.tf_buffer, self)
        self.cartesian_client = self.create_client(GetCartesianPath, "/compute_cartesian_path")
        self.trajectory_client = ActionClient(
            self,
            FollowJointTrajectory,
            f"/{args.arm_side}_joint_trajectory_controller/follow_joint_trajectory",
        )

    def on_state(self, msg):
        names = [f'openarm_{self.arm_side}_joint{i}' for i in range(1, 8)]
        if not all(name in msg.name for name in names) or len(msg.velocity) != len(msg.name):
            self.stationary = False
            return
        self.state_received = time.monotonic()
        self.stationary = all(math.isfinite(msg.velocity[msg.name.index(name)]) and
                              abs(msg.velocity[msg.name.index(name)]) <= 0.05 for name in names)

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
                stamp = rclpy.time.Time.from_msg(transform.header.stamp)
                age = (self.get_clock().now() - stamp).nanoseconds / 1e9
                if not 0 <= age <= 0.5:
                    continue
                pose = Pose()
                pose.position.x = transform.transform.translation.x
                pose.position.y = transform.transform.translation.y
                pose.position.z = transform.transform.translation.z
                pose.orientation = transform.transform.rotation
                return pose
            except Exception:
                pass
        raise RuntimeError(f"Cannot read TF from {self.frame_id} to {self.target_link}")

    def run(self) -> bool:
        if not self.cartesian_client.wait_for_service(timeout_sec=10.0):
            raise RuntimeError("Cannot connect to /compute_cartesian_path. Is move_group running?")
        if self.args.execute and not self.trajectory_client.wait_for_server(timeout_sec=10.0):
            raise RuntimeError(f"Cannot connect to /{self.arm_side}_joint_trajectory_controller/follow_joint_trajectory.")

        current = self.lookup_current_pose()
        delta_norm = math.sqrt(self.args.dx * self.args.dx + self.args.dy * self.args.dy + self.args.dz * self.args.dz)
        if delta_norm > self.args.max_delta_m + 1e-12:
            raise RuntimeError(f"Refusing delta {delta_norm:.4f}m > max_delta_m {self.args.max_delta_m:.4f}m")

        target = Pose()
        target.position.x = current.position.x + float(self.args.dx)
        target.position.y = current.position.y + float(self.args.dy)
        target.position.z = current.position.z + float(self.args.dz)
        target.orientation = current.orientation
        if self.args.top_down_closing_yaw_deg is not None:
            # Stock tool: approach +Z, closing +Y. Rotate about BASE Z.
            angle = math.radians(self.args.top_down_closing_yaw_deg + 90.0) / 2.0
            target.orientation.x = math.cos(angle)
            target.orientation.y = math.sin(angle)
            target.orientation.z = 0.0
            target.orientation.w = 0.0
        self.target_orientation = current.orientation
        self.resolved_target_xyz = (float(target.position.x), float(target.position.y), float(target.position.z))
        self.get_logger().info(
            "Cartesian delta target: "
            f"current=({current.position.x:.4f},{current.position.y:.4f},{current.position.z:.4f}) "
            f"delta=({self.args.dx:+.4f},{self.args.dy:+.4f},{self.args.dz:+.4f}) "
            f"target=({target.position.x:.4f},{target.position.y:.4f},{target.position.z:.4f})"
        )

        request = GetCartesianPath.Request()
        request.header.frame_id = self.frame_id
        request.header.stamp = self.get_clock().now().to_msg()
        request.start_state = RobotState()
        request.start_state.is_diff = True
        request.group_name = self.group_name
        request.link_name = self.target_link
        request.waypoints = [target]
        request.max_step = self.args.max_step
        request.jump_threshold = self.args.jump_threshold
        request.avoid_collisions = True

        future = self.cartesian_client.call_async(request)
        rclpy.spin_until_future_complete(self, future, timeout_sec=15.0)
        if not future.done() or future.result() is None:
            self.get_logger().error("Timed out waiting for /compute_cartesian_path")
            return False
        response = future.result()
        points = response.solution.joint_trajectory.points
        self.get_logger().info(
            f"Cartesian path fraction={response.fraction:.3f}, error_code={response.error_code.val}, points={len(points)}"
        )
        if response.fraction < self.args.min_fraction or not points:
            self.get_logger().error(f"Cartesian path incomplete: fraction={response.fraction:.3f}")
            return False
        self.time_parameterize(response.solution.joint_trajectory)
        if not self.args.execute:
            self.get_logger().info("Plan-only: Cartesian delta path is valid, not executing.")
            return True

        goal = FollowJointTrajectory.Goal()
        goal.trajectory = response.solution.joint_trajectory
        goal.goal_time_tolerance = Duration(sec=24, nanosec=0)
        for joint_name in goal.trajectory.joint_names:
            goal.goal_tolerance.append(
                JointTolerance(name=joint_name, position=self.args.joint_tolerance, velocity=0.10, acceleration=0.0)
            )
        future = self.trajectory_client.send_goal_async(goal)
        future.add_done_callback(self.on_goal)
        while rclpy.ok() and not self.done:
            rclpy.spin_once(self, timeout_sec=0.1)
        return self.success and self.wait_for_settled_target()

    def time_parameterize(self, trajectory) -> None:
        points = trajectory.points
        if not points:
            return
        cumulative = 0.3
        previous = points[0].positions
        points[0].time_from_start = Duration(sec=0, nanosec=300_000_000)
        for point in points[1:]:
            max_delta = max(abs(a - b) for a, b in zip(previous, point.positions))
            cumulative += max(0.15, max_delta / max(self.args.speed, 1e-3))
            sec = int(math.floor(cumulative))
            point.time_from_start = Duration(sec=sec, nanosec=int((cumulative - sec) * 1e9))
            point.velocities = []
            point.accelerations = []
            previous = point.positions
        final = points[-1]
        hold = type(final)()
        hold.positions = list(final.positions)
        hold.velocities = [0.0] * len(final.positions)
        hold.time_from_start = Duration(sec=int(math.ceil(cumulative + self.args.hold_sec)), nanosec=0)
        points.append(hold)

    def on_goal(self, future) -> None:
        handle = future.result()
        if not handle.accepted:
            self.get_logger().error("FollowJointTrajectory goal rejected")
            self.done = True
            self.success = False
            return
        handle.get_result_async().add_done_callback(self.on_result)

    def on_result(self, future) -> None:
        result = future.result().result
        if result.error_code != result.SUCCESSFUL:
            self.get_logger().error(f"FollowJointTrajectory failed: error_code={result.error_code}, error_string={result.error_string}")
            self.success = False
        else:
            self.success = True
        self.done = True

    def wait_for_settled_target(self) -> bool:
        self.get_logger().info('Controller completed; waiting for fresh, stable TCP feedback')
        deadline = time.monotonic() + self.args.settle_timeout
        stable_since = None
        while rclpy.ok() and time.monotonic() < deadline:
            rclpy.spin_once(self, timeout_sec=0.1)
            if time.monotonic() - self.state_received > 0.5:
                self.get_logger().error('Joint feedback lost during settling')
                return False
            passed = self.verify_target() and self.stationary
            now = time.monotonic()
            if not passed:
                stable_since = None
            elif stable_since is None:
                stable_since = now
            elif now - stable_since >= self.args.stable_duration:
                self.get_logger().info('TCP arrival remained within tolerance for the required stable interval')
                return True
        self.get_logger().error('TCP did not settle before timeout; no further movement requested')
        return False

    def verify_target(self) -> bool:
        if self.resolved_target_xyz is None:
            return False
        actual = self.lookup_current_pose()
        target = self.resolved_target_xyz
        error = math.sqrt(
            (actual.position.x - target[0]) ** 2
            + (actual.position.y - target[1]) ** 2
            + (actual.position.z - target[2]) ** 2
        )
        qa, qt = actual.orientation, self.target_orientation
        a, b = [qa.x, qa.y, qa.z, qa.w], [qt.x, qt.y, qt.z, qt.w]
        norm = math.sqrt(sum(v*v for v in a) * sum(v*v for v in b))
        rotation_error = math.degrees(2 * math.acos(min(1.0, abs(sum(x*y for x,y in zip(a,b))) / norm))) if norm > 0 else math.inf
        self.get_logger().info(
            "TCP verification: "
            f"target=({target[0]:.4f},{target[1]:.4f},{target[2]:.4f}) "
            f"actual=({actual.position.x:.4f},{actual.position.y:.4f},{actual.position.z:.4f}) "
            f"error={error:.4f}m rotation_error={rotation_error:.2f}deg",
            throttle_duration_sec=1.0,
        )
        return error <= self.args.tcp_tolerance and rotation_error <= self.args.rotation_tolerance_deg


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Move TCP by a small Cartesian base-frame delta.")
    parser.add_argument("--arm-side", choices=["right", "left"], default="right")
    parser.add_argument("--frame-id", default="openarm_body_link0")
    parser.add_argument("--target-link", default=None)
    parser.add_argument("--dx", type=float, default=0.0)
    parser.add_argument("--dy", type=float, default=0.0)
    parser.add_argument("--dz", type=float, default=0.0)
    parser.add_argument("--max-delta-m", type=float, default=0.010)
    parser.add_argument("--max-step", type=float, default=0.002)
    parser.add_argument("--jump-threshold", type=float, default=2.0)
    parser.add_argument("--min-fraction", type=float, default=0.99)
    parser.add_argument("--speed", type=float, default=0.08)
    parser.add_argument("--hold-sec", type=float, default=2.0)
    parser.add_argument("--joint-tolerance", type=float, default=0.02)
    parser.add_argument("--tcp-tolerance", type=float, default=0.004)
    parser.add_argument("--rotation-tolerance-deg", type=float, default=2.0)
    parser.add_argument("--settle-timeout", type=float, default=30.0)
    parser.add_argument("--stable-duration", type=float, default=3.0)
    parser.add_argument("--top-down-closing-yaw-deg", type=float, default=None,
                        help="Stock gripper only: fixed downward approach; closing direction yaw about base Z, 0=X, 90=Y")
    parser.add_argument("--execute", action="store_true")
    parser.add_argument("--allow-execute", action="store_true")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    positive = [args.settle_timeout, args.stable_duration, args.tcp_tolerance,
                args.rotation_tolerance_deg, args.speed, args.max_step]
    if not all(math.isfinite(v) and v > 0 for v in positive) or args.stable_duration > args.settle_timeout:
        raise ValueError('Invalid motion or settling limits')
    if args.top_down_closing_yaw_deg is not None and not math.isfinite(args.top_down_closing_yaw_deg):
        raise ValueError('Invalid closing yaw')
    if args.execute and not args.allow_execute:
        print("--execute requires --allow-execute", file=sys.stderr)
        return 2
    rclpy.init()
    node = CartesianDeltaMove(args)
    try:
        return 0 if node.run() else 1
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == "__main__":
    raise SystemExit(main())
