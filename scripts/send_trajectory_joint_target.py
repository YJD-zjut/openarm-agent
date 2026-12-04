#!/usr/bin/env python3
from __future__ import annotations

import argparse
import math
import time

import rclpy
from builtin_interfaces.msg import Duration
from control_msgs.action import FollowJointTrajectory
from control_msgs.msg import JointTolerance
from rclpy.action import ActionClient
from rclpy.node import Node
from sensor_msgs.msg import JointState
from trajectory_msgs.msg import JointTrajectory, JointTrajectoryPoint


def set_duration(msg: Duration, seconds: float) -> None:
    seconds = max(0.0, float(seconds))
    whole = int(seconds)
    msg.sec = whole
    msg.nanosec = int(round((seconds - whole) * 1e9))
    if msg.nanosec >= 1_000_000_000:
        msg.sec += 1
        msg.nanosec -= 1_000_000_000


class TrajectoryJointTargetSender(Node):
    def __init__(self, arm_side: str) -> None:
        super().__init__("trajectory_joint_target_sender")
        self.arm_side = arm_side
        self.joint_names = [f"openarm_{arm_side}_joint{idx}" for idx in range(1, 8)]
        self.current: list[float] | None = None
        self.done = False
        self.success = False
        self.create_subscription(JointState, "/joint_states", self._on_joint_state, 10)
        self.client = ActionClient(
            self,
            FollowJointTrajectory,
            f"/{arm_side}_joint_trajectory_controller/follow_joint_trajectory",
        )
        if not self.client.wait_for_server(timeout_sec=10.0):
            raise RuntimeError(f"{arm_side}_joint_trajectory_controller action is not available")

    def _on_joint_state(self, msg: JointState) -> None:
        values = []
        for name in self.joint_names:
            try:
                values.append(float(msg.position[msg.name.index(name)]))
            except ValueError:
                return
        self.current = values

    def wait_for_current(self, timeout_sec: float) -> list[float]:
        deadline = time.monotonic() + timeout_sec
        while rclpy.ok() and time.monotonic() < deadline:
            rclpy.spin_once(self, timeout_sec=0.1)
            if self.current is not None:
                return list(self.current)
        raise RuntimeError("Timed out waiting for /joint_states")

    def send(
        self,
        target: list[float],
        duration: float,
        start_hold: float,
        steps: int,
        post_hold: float,
        goal_tolerance: float,
        velocity_tolerance: float,
        verify_tolerance: float,
    ) -> None:
        current = self.wait_for_current(timeout_sec=3.0)
        self.target = list(target)
        self.verify_tolerance = float(verify_tolerance)
        print("Current deg:", [round(math.degrees(v), 1) for v in current])
        print("Target deg :", [round(math.degrees(v), 1) for v in target])
        print(f"Max delta  : {math.degrees(max(abs(a - b) for a, b in zip(current, target))):.1f} deg")

        trajectory = JointTrajectory()
        trajectory.joint_names = list(self.joint_names)

        hold = JointTrajectoryPoint()
        hold.positions = list(current)
        set_duration(hold.time_from_start, start_hold)
        trajectory.points.append(hold)

        steps = max(1, int(steps))
        for idx in range(1, steps + 1):
            ratio = idx / float(steps)
            point = JointTrajectoryPoint()
            point.positions = [
                (1.0 - ratio) * current_val + ratio * target_val
                for current_val, target_val in zip(current, target)
            ]
            set_duration(point.time_from_start, start_hold + ratio * duration)
            trajectory.points.append(point)

        if post_hold > 1e-6:
            final_hold = JointTrajectoryPoint()
            final_hold.positions = list(target)
            final_hold.velocities = [0.0] * len(target)
            set_duration(final_hold.time_from_start, start_hold + duration + post_hold)
            trajectory.points.append(final_hold)

        goal = FollowJointTrajectory.Goal()
        goal.trajectory = trajectory
        goal.goal_time_tolerance = Duration(sec=8, nanosec=0)
        for joint_name in self.joint_names:
            goal.goal_tolerance.append(
                JointTolerance(name=joint_name, position=goal_tolerance, velocity=velocity_tolerance)
            )
        future = self.client.send_goal_async(goal)
        future.add_done_callback(self._on_goal_response)

    def _on_goal_response(self, future) -> None:
        handle = future.result()
        if not handle.accepted:
            self.get_logger().error("Trajectory goal rejected")
            self.done = True
            self.success = False
            return
        handle.get_result_async().add_done_callback(self._on_result)

    def _on_result(self, future) -> None:
        result = future.result().result
        controller_success = result.error_code == result.SUCCESSFUL
        if not controller_success:
            self.get_logger().error(
                f"FollowJointTrajectory failed: error_code={result.error_code}, error_string={result.error_string}"
            )
            self.success = False
            self.done = True
            return
        try:
            if self.current is None:
                raise RuntimeError("No latest /joint_states available")
            actual = list(self.current)
            errors = [abs(a - b) for a, b in zip(actual, self.target)]
            max_error = max(errors)
            print("Actual deg:", [round(math.degrees(v), 1) for v in actual])
            print(f"Max final joint error: {math.degrees(max_error):.3f} deg")
            if max_error > self.verify_tolerance:
                self.get_logger().error(
                    f"Final joint error too large: {math.degrees(max_error):.3f} deg "
                    f"> {math.degrees(self.verify_tolerance):.3f} deg"
                )
                self.success = False
            else:
                self.get_logger().info("FollowJointTrajectory succeeded and joint state verified")
                self.success = True
        except Exception as exc:
            self.get_logger().error(f"Failed to verify final joint state: {exc}")
            self.success = False
        finally:
            self.done = True


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Send a slow joint target through JointTrajectoryController.")
    parser.add_argument("--arm-side", choices=["right", "left"], required=True)
    parser.add_argument("--joints", type=float, nargs=7, required=True)
    parser.add_argument("--duration", type=float, default=20.0)
    parser.add_argument("--start-hold", type=float, default=2.0)
    parser.add_argument("--post-hold", type=float, default=2.0)
    parser.add_argument("--steps", type=int, default=1)
    parser.add_argument("--goal-tolerance", type=float, default=0.025)
    parser.add_argument("--velocity-tolerance", type=float, default=0.08)
    parser.add_argument("--verify-tolerance", type=float, default=0.025)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    rclpy.init()
    node = TrajectoryJointTargetSender(args.arm_side)
    try:
        node.send(
            [float(v) for v in args.joints],
            args.duration,
            args.start_hold,
            args.steps,
            args.post_hold,
            args.goal_tolerance,
            args.velocity_tolerance,
            args.verify_tolerance,
        )
        deadline = time.monotonic() + args.start_hold + args.duration + args.post_hold + 15.0
        while rclpy.ok() and not node.done and time.monotonic() < deadline:
            rclpy.spin_once(node, timeout_sec=0.1)
        if not node.done:
            print("Timed out waiting for FollowJointTrajectory result")
            return 1
        return 0 if node.success else 1
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == "__main__":
    raise SystemExit(main())
