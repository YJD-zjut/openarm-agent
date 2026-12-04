#!/usr/bin/env python3
from __future__ import annotations

import argparse
import re
import subprocess
import sys
import time

import rclpy
from builtin_interfaces.msg import Duration
from control_msgs.action import FollowJointTrajectory
from control_msgs.msg import JointTolerance
from rclpy.action import ActionClient
from rclpy.node import Node
from sensor_msgs.msg import JointState
from std_msgs.msg import Float64MultiArray
from trajectory_msgs.msg import JointTrajectoryPoint


class ForwardHoldPublisher(Node):
    def __init__(self, arm_side: str) -> None:
        super().__init__("safe_controller_hold")
        self.arm_side = arm_side
        self.joint_names = [f"openarm_{arm_side}_joint{i}" for i in range(1, 8)]
        self.current: list[float] | None = None
        self.create_subscription(JointState, "/joint_states", self.on_joint_state, 10)
        self.publisher = self.create_publisher(
            Float64MultiArray,
            f"/{arm_side}_forward_position_controller/commands",
            10,
        )
        self.jtc_client = ActionClient(
            self,
            FollowJointTrajectory,
            f"/{arm_side}_joint_trajectory_controller/follow_joint_trajectory",
        )
        self.done = False
        self.success = False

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

    def publish_hold(self, target: list[float], duration: float, rate_hz: float) -> None:
        period = 1.0 / max(rate_hz, 1.0)
        deadline = time.monotonic() + max(duration, period)
        msg = Float64MultiArray()
        msg.data = [float(value) for value in target]
        while rclpy.ok() and time.monotonic() < deadline:
            self.publisher.publish(msg)
            rclpy.spin_once(self, timeout_sec=0.0)
            time.sleep(period)

    def send_jtc_hold_current(self, duration: float) -> list[float]:
        if not self.jtc_client.wait_for_server(timeout_sec=10.0):
            raise RuntimeError(f"{self.arm_side}_joint_trajectory_controller action is not available")
        current = self.wait_for_current()
        goal = FollowJointTrajectory.Goal()
        goal.trajectory.joint_names = list(self.joint_names)
        point = JointTrajectoryPoint()
        point.positions = list(current)
        point.velocities = [0.0] * len(current)
        set_duration(point.time_from_start, max(0.5, duration))
        hold = JointTrajectoryPoint()
        hold.positions = list(current)
        hold.velocities = [0.0] * len(current)
        set_duration(hold.time_from_start, max(0.5, duration) + 1.0)
        goal.trajectory.points = [point, hold]
        goal.goal_time_tolerance = Duration(sec=12, nanosec=0)
        for joint_name in self.joint_names:
            goal.goal_tolerance.append(
                JointTolerance(name=joint_name, position=0.20, velocity=0.12, acceleration=0.0)
            )
        future = self.jtc_client.send_goal_async(goal)
        future.add_done_callback(self.on_jtc_goal)
        deadline = time.monotonic() + max(0.5, duration) + 12.0
        while rclpy.ok() and not self.done and time.monotonic() < deadline:
            rclpy.spin_once(self, timeout_sec=0.05)
        if not self.done:
            self.get_logger().warn("Timed out waiting for JTC hold-current result; continuing with current state")
            return current
        if not self.success:
            self.get_logger().warn("JTC hold-current action reported failure; continuing with current state")
            return current
        return current

    def on_jtc_goal(self, future) -> None:
        goal_handle = future.result()
        if not goal_handle.accepted:
            self.done = True
            self.success = False
            return
        goal_handle.get_result_async().add_done_callback(self.on_jtc_result)

    def on_jtc_result(self, future) -> None:
        result = future.result().result
        self.success = result.error_code == result.SUCCESSFUL
        self.done = True


def set_duration(msg: Duration, seconds: float) -> None:
    whole = int(seconds)
    msg.sec = whole
    msg.nanosec = int(round((seconds - whole) * 1e9))


def run_ros2(args: list[str], allow_failure: bool = False) -> subprocess.CompletedProcess:
    result = subprocess.run(["ros2", *args], capture_output=True, text=True)
    if result.returncode != 0 and not allow_failure:
        raise RuntimeError(
            f"ros2 {' '.join(args)} failed rc={result.returncode}: "
            f"{result.stderr.strip() or result.stdout.strip()}"
        )
    return result


def list_controllers() -> str:
    return run_ros2(["control", "list_controllers"]).stdout


def ensure_loaded(controller: str) -> None:
    listing = list_controllers()
    if controller in listing:
        return
    run_ros2(["control", "load_controller", "--set-state", "inactive", controller])


def switch_controllers(activate: list[str], deactivate: list[str]) -> None:
    cmd = ["control", "switch_controllers"]
    for controller in deactivate:
        cmd.extend(["--deactivate", controller])
    for controller in activate:
        cmd.extend(["--activate", controller])
    cmd.extend(["--strict", "--activate-asap"])
    run_ros2(cmd)


def is_active(controller: str) -> bool:
    ansi_re = re.compile(r"\x1b\[[0-9;]*m")
    for line in list_controllers().splitlines():
        line = ansi_re.sub("", line)
        if line.split()[:1] == [controller]:
            fields = line.split()
            return len(fields) >= 3 and fields[2] == "active"
    return False


def switch_to_forward(arm_side: str) -> None:
    forward = f"{arm_side}_forward_position_controller"
    jtc = f"{arm_side}_joint_trajectory_controller"
    ensure_loaded(forward)
    if is_active(forward) and not is_active(jtc):
        return
    switch_controllers(activate=[forward], deactivate=[jtc])


def switch_to_jtc(arm_side: str) -> None:
    forward = f"{arm_side}_forward_position_controller"
    jtc = f"{arm_side}_joint_trajectory_controller"
    ensure_loaded(forward)
    if is_active(jtc) and not is_active(forward):
        return
    switch_controllers(activate=[jtc], deactivate=[forward])


def hold_current_forward(arm_side: str, duration: float, rate_hz: float) -> list[float]:
    rclpy.init()
    node = ForwardHoldPublisher(arm_side)
    try:
        current = node.wait_for_current()
        node.publish_hold(current, duration=duration, rate_hz=rate_hz)
        return current
    finally:
        node.destroy_node()
        rclpy.shutdown()


def hold_current_jtc(arm_side: str, duration: float) -> list[float]:
    rclpy.init()
    node = ForwardHoldPublisher(arm_side)
    try:
        return node.send_jtc_hold_current(duration=duration)
    finally:
        node.destroy_node()
        rclpy.shutdown()


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Safe OpenArm controller switching and forward hold helper.")
    parser.add_argument(
        "--mode",
        choices=["prepare-jtc", "hold-forward", "jtc-active"],
        required=True,
    )
    parser.add_argument("--arm-side", choices=["left", "right"], default="right")
    parser.add_argument("--hold-duration", type=float, default=1.0)
    parser.add_argument("--publish-hz", type=float, default=50.0)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    if args.mode == "prepare-jtc":
        switch_to_jtc(args.arm_side)
        current = hold_current_jtc(args.arm_side, args.hold_duration)
        print("JTC held current joints:", [round(v, 6) for v in current])
        return 0
    if args.mode == "hold-forward":
        switch_to_forward(args.arm_side)
        current = hold_current_forward(args.arm_side, args.hold_duration, args.publish_hz)
        print("Forward holding current joints:", [round(v, 6) for v in current])
        return 0
    if args.mode == "jtc-active":
        switch_to_jtc(args.arm_side)
        print(f"{args.arm_side}_joint_trajectory_controller active")
        return 0
    raise AssertionError(args.mode)


if __name__ == "__main__":
    sys.exit(main())
