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
from trajectory_msgs.msg import JointTrajectoryPoint


class FJTJointTarget(Node):
    def __init__(
        self,
        arm_side: str,
        joints: list[float],
        move_duration: float,
        hold_duration: float,
        tolerance: float,
    ) -> None:
        super().__init__("send_fjt_joint_target")
        self.arm_side = arm_side
        self.target = joints
        self.move_duration = move_duration
        self.hold_duration = hold_duration
        self.tolerance = tolerance
        self.joint_names = [f"openarm_{arm_side}_joint{i}" for i in range(1, 8)]
        self.current: list[float] | None = None
        self.done = False
        self.success = False
        self.create_subscription(JointState, "/joint_states", self.on_joint_state, 10)
        self.client = ActionClient(
            self,
            FollowJointTrajectory,
            f"/{arm_side}_joint_trajectory_controller/follow_joint_trajectory",
        )

    def on_joint_state(self, msg: JointState) -> None:
        positions = []
        for name in self.joint_names:
            try:
                positions.append(float(msg.position[msg.name.index(name)]))
            except ValueError:
                return
        self.current = positions

    def wait_for_current(self, timeout_sec: float = 3.0) -> list[float]:
        deadline = time.monotonic() + timeout_sec
        while rclpy.ok() and time.monotonic() < deadline:
            rclpy.spin_once(self, timeout_sec=0.05)
            if self.current is not None:
                return list(self.current)
        raise RuntimeError("Timed out waiting for /joint_states")

    def run(self) -> bool:
        if not self.client.wait_for_server(timeout_sec=10.0):
            raise RuntimeError(f"Controller action for {self.arm_side} arm is not available")
        start = self.wait_for_current()
        print("Current deg:", [round(math.degrees(v), 3) for v in start])
        print("Target deg :", [round(math.degrees(v), 3) for v in self.target])
        print(
            "Delta deg  :",
            [round(math.degrees(t - s), 3) for s, t in zip(start, self.target)],
        )

        goal = FollowJointTrajectory.Goal()
        goal.trajectory.joint_names = list(self.joint_names)
        start_point = JointTrajectoryPoint()
        start_point.positions = list(start)
        start_point.velocities = [0.0] * len(start)
        start_point.time_from_start = Duration(sec=0, nanosec=250_000_000)
        target_point = JointTrajectoryPoint()
        target_point.positions = list(self.target)
        target_point.velocities = [0.0] * len(self.target)
        set_duration(target_point.time_from_start, self.move_duration)
        hold_point = JointTrajectoryPoint()
        hold_point.positions = list(self.target)
        hold_point.velocities = [0.0] * len(self.target)
        set_duration(hold_point.time_from_start, self.move_duration + self.hold_duration)
        goal.trajectory.points = [start_point, target_point, hold_point]
        goal.goal_time_tolerance = Duration(sec=20, nanosec=0)
        for joint_name in self.joint_names:
            goal.goal_tolerance.append(
                JointTolerance(name=joint_name, position=self.tolerance, velocity=0.08, acceleration=0.0)
            )

        future = self.client.send_goal_async(goal)
        future.add_done_callback(self.on_goal)
        timeout = time.monotonic() + self.move_duration + self.hold_duration + 25.0
        while rclpy.ok() and not self.done and time.monotonic() < timeout:
            rclpy.spin_once(self, timeout_sec=0.1)
        if not self.done:
            self.get_logger().error("Timed out waiting for FollowJointTrajectory result")
            return False
        if not self.success:
            return False
        return self.verify_target()

    def on_goal(self, future) -> None:
        goal_handle = future.result()
        if not goal_handle.accepted:
            self.get_logger().error("FollowJointTrajectory goal rejected")
            self.done = True
            self.success = False
            return
        goal_handle.get_result_async().add_done_callback(self.on_result)

    def on_result(self, future) -> None:
        result = future.result().result
        if result.error_code != result.SUCCESSFUL:
            self.get_logger().error(
                f"FollowJointTrajectory failed: error_code={result.error_code}, "
                f"error_string={result.error_string}"
            )
            self.success = False
        else:
            self.success = True
        self.done = True

    def verify_target(self) -> bool:
        current = self.wait_for_current(timeout_sec=2.0)
        errors = [abs(a - b) for a, b in zip(current, self.target)]
        max_error = max(errors)
        print("Final deg :", [round(math.degrees(v), 3) for v in current])
        print("Error deg :", [round(math.degrees(v), 3) for v in errors])
        if max_error > self.tolerance:
            self.get_logger().error(
                f"Target not reached: max error {math.degrees(max_error):.3f} deg "
                f"> tolerance {math.degrees(self.tolerance):.3f} deg"
            )
            return False
        return True


def set_duration(msg: Duration, seconds: float) -> None:
    whole = int(seconds)
    msg.sec = whole
    msg.nanosec = int(round((seconds - whole) * 1e9))


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Send a joint target through FollowJointTrajectory.")
    parser.add_argument("--arm-side", choices=["left", "right"], default="right")
    parser.add_argument("--joints", type=float, nargs=7, required=True)
    parser.add_argument("--move-duration", type=float, default=12.0)
    parser.add_argument("--hold-duration", type=float, default=4.0)
    parser.add_argument("--tolerance", type=float, default=0.08)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    rclpy.init()
    node = FJTJointTarget(args.arm_side, args.joints, args.move_duration, args.hold_duration, args.tolerance)
    try:
        return 0 if node.run() else 1
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == "__main__":
    raise SystemExit(main())
