#!/usr/bin/env python3
"""Experimental bounded execution of a small MoveIt Cartesian path.

This remains a diagnostic tool. Real-robot tests on 2026-07-29 did not establish
repeatable sub-millimeter tracking, so it must not be used for insertion.
"""

from __future__ import annotations

import argparse
import json
import math
import threading
import time
from pathlib import Path

import rclpy
import tf2_ros
from geometry_msgs.msg import Pose
from moveit_msgs.msg import RobotState
from moveit_msgs.srv import GetCartesianPath
from rclpy.node import Node
from sensor_msgs.msg import JointState
from std_msgs.msg import Float64MultiArray
from trajectory_msgs.msg import JointTrajectory, JointTrajectoryPoint

from safe_controller_hold import ensure_loaded, is_active, switch_to_forward, switch_to_jtc


class ForwardCartesianDelta(Node):
    def __init__(self, args: argparse.Namespace) -> None:
        super().__init__("stream_cartesian_delta_forward_position")
        self.args = args
        self.arm_side = args.arm_side
        self.joint_names = [f"openarm_{self.arm_side}_joint{i}" for i in range(1, 8)]
        self.target_link = args.target_link or f"openarm_{self.arm_side}_hand_tcp"
        self.group_name = f"{self.arm_side}_arm"

        self.current_joints: list[float] | None = None
        self.command_target: list[float] | None = None
        self.last_published_command: list[float] | None = None
        self.integral_bias = [0.0] * len(self.joint_names)
        self.feedback_enabled = False
        self.command_lock = threading.Lock()
        self.publisher_stop = threading.Event()
        self.publisher_thread: threading.Thread | None = None

        self.create_subscription(JointState, "/joint_states", self.on_joint_state, 20)
        if args.backend == "forward-position":
            self.publisher = self.create_publisher(
                Float64MultiArray,
                f"/{self.arm_side}_forward_position_controller/commands",
                20,
            )
        else:
            self.publisher = self.create_publisher(
                JointTrajectory,
                f"/{self.arm_side}_joint_trajectory_controller/joint_trajectory",
                20,
            )
        self.tf_buffer = tf2_ros.Buffer()
        self.tf_listener = tf2_ros.TransformListener(self.tf_buffer, self)
        self.cartesian_client = self.create_client(GetCartesianPath, "/compute_cartesian_path")

    def on_joint_state(self, msg: JointState) -> None:
        values: list[float] = []
        for name in self.joint_names:
            try:
                values.append(float(msg.position[msg.name.index(name)]))
            except (ValueError, IndexError):
                return
        self.current_joints = values

    def spin_until_ready(self, timeout_sec: float = 4.0) -> None:
        deadline = time.monotonic() + timeout_sec
        while rclpy.ok() and time.monotonic() < deadline:
            rclpy.spin_once(self, timeout_sec=0.05)
            if self.current_joints is not None:
                try:
                    self.lookup_tcp()
                    return
                except Exception:
                    pass
        raise RuntimeError("Timed out waiting for joint states and TCP TF")

    def lookup_tcp(self) -> list[float]:
        transform = self.tf_buffer.lookup_transform(
            self.args.frame_id,
            self.target_link,
            rclpy.time.Time(),
            timeout=rclpy.duration.Duration(seconds=0.2),
        )
        return [
            float(transform.transform.translation.x),
            float(transform.transform.translation.y),
            float(transform.transform.translation.z),
        ]

    def plan(self) -> tuple[list[float], list[list[float]], list[float]]:
        before_tcp = self.lookup_tcp()
        start = list(self.current_joints or [])
        if self.args.hold_current_only:
            print(
                f"hold-current plan before_tcp={[round(v, 6) for v in before_tcp]}",
                flush=True,
            )
            return start, [start], before_tcp

        if not self.cartesian_client.wait_for_service(timeout_sec=10.0):
            raise RuntimeError("Cannot connect to /compute_cartesian_path; move_group is not running")

        target = Pose()
        target.position.x = before_tcp[0] + self.args.dx
        target.position.y = before_tcp[1] + self.args.dy
        target.position.z = before_tcp[2] + self.args.dz
        current_tf = self.tf_buffer.lookup_transform(
            self.args.frame_id,
            self.target_link,
            rclpy.time.Time(),
            timeout=rclpy.duration.Duration(seconds=0.2),
        )
        target.orientation = current_tf.transform.rotation

        delta_norm = math.sqrt(self.args.dx**2 + self.args.dy**2 + self.args.dz**2)
        if delta_norm <= 0.0 or delta_norm > self.args.max_delta_m:
            raise RuntimeError(
                f"Requested delta {delta_norm:.4f} m is outside (0, {self.args.max_delta_m:.4f}] m"
            )
        if target.position.z < self.args.min_tcp_z:
            raise RuntimeError(
                f"Target TCP z={target.position.z:.4f} m is below min_tcp_z={self.args.min_tcp_z:.4f} m"
            )

        request = GetCartesianPath.Request()
        request.header.frame_id = self.args.frame_id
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
            raise RuntimeError("Timed out waiting for Cartesian path")
        response = future.result()
        trajectory = response.solution.joint_trajectory
        if response.fraction < self.args.min_fraction or not trajectory.points:
            raise RuntimeError(f"Cartesian path incomplete: fraction={response.fraction:.3f}")
        if trajectory.joint_names != self.joint_names:
            raise RuntimeError(
                f"Unexpected joint order: {trajectory.joint_names}; expected {self.joint_names}"
            )

        path = [list(point.positions) for point in trajectory.points]
        max_joint_delta = max(
            abs(path[-1][index] - start[index]) for index in range(len(self.joint_names))
        )
        if max_joint_delta > self.args.max_joint_delta:
            raise RuntimeError(
                f"Planned max joint delta {max_joint_delta:.4f} rad exceeds "
                f"{self.args.max_joint_delta:.4f} rad"
            )

        target_tcp = [target.position.x, target.position.y, target.position.z]
        print(
            f"plan fraction={response.fraction:.3f} points={len(path)} "
            f"before_tcp={[round(v, 6) for v in before_tcp]} "
            f"target_tcp={[round(v, 6) for v in target_tcp]} "
            f"max_joint_delta={max_joint_delta:.6f} rad",
            flush=True,
        )
        return start, path, target_tcp

    def set_command_target(self, values: list[float]) -> None:
        with self.command_lock:
            self.command_target = [float(value) for value in values]

    def publish_loop(self) -> None:
        period = 1.0 / self.args.publish_hz
        while rclpy.ok() and not self.publisher_stop.is_set():
            with self.command_lock:
                reference = None if self.command_target is None else list(self.command_target)
                feedback_enabled = self.feedback_enabled
            actual = None if self.current_joints is None else list(self.current_joints)
            if reference is not None:
                command = list(reference)
                if feedback_enabled and actual is not None:
                    for index, (desired, measured) in enumerate(zip(reference, actual)):
                        error = desired - measured
                        self.integral_bias[index] += self.args.outer_ki * error * period
                        self.integral_bias[index] = max(
                            -self.args.max_compensation_rad,
                            min(self.args.max_compensation_rad, self.integral_bias[index]),
                        )
                        correction = self.args.outer_kp * error + self.integral_bias[index]
                        correction = max(
                            -self.args.max_compensation_rad,
                            min(self.args.max_compensation_rad, correction),
                        )
                        command[index] = desired + correction
                if self.args.backend == "forward-position":
                    msg = Float64MultiArray()
                    msg.data = command
                else:
                    msg = JointTrajectory()
                    msg.header.stamp = self.get_clock().now().to_msg()
                    msg.joint_names = list(self.joint_names)
                    point = JointTrajectoryPoint()
                    point.positions = command
                    horizon = max(self.args.command_horizon_sec, 0.8 * period)
                    whole = int(horizon)
                    point.time_from_start.sec = whole
                    point.time_from_start.nanosec = int(round((horizon - whole) * 1e9))
                    msg.points = [point]
                self.publisher.publish(msg)
                self.last_published_command = list(command)
            time.sleep(period)

    def start_publisher(self, initial: list[float]) -> None:
        self.set_command_target(initial)
        self.publisher_thread = threading.Thread(target=self.publish_loop, daemon=True)
        self.publisher_thread.start()
        deadline = time.monotonic() + 0.35
        while time.monotonic() < deadline:
            rclpy.spin_once(self, timeout_sec=0.02)

    def stop_publisher(self) -> None:
        self.publisher_stop.set()
        if self.publisher_thread is not None:
            self.publisher_thread.join(timeout=1.0)

    def stream_segment(self, start: list[float], target: list[float]) -> None:
        max_delta = max(abs(a - b) for a, b in zip(start, target))
        duration = max(self.args.min_segment_sec, max_delta / self.args.max_joint_speed)
        steps = max(2, int(math.ceil(duration * self.args.publish_hz)))
        period = duration / steps
        for step in range(1, steps + 1):
            alpha = step / steps
            command = [(1.0 - alpha) * a + alpha * b for a, b in zip(start, target)]
            self.set_command_target(command)
            rclpy.spin_once(self, timeout_sec=0.0)
            time.sleep(period)

    def settle_jtc_topic(self, target_joints: list[float], target_tcp: list[float]) -> None:
        self.feedback_enabled = False
        stable_cycles = 0
        cycles = max(1, int(math.ceil(self.args.hold_sec / self.args.outer_update_sec)))
        for _ in range(cycles):
            actual = list(self.current_joints or target_joints)
            for index, (desired, measured) in enumerate(zip(target_joints, actual)):
                error = desired - measured
                self.integral_bias[index] += (
                    self.args.outer_ki * error * self.args.outer_update_sec
                )
                self.integral_bias[index] = max(
                    -self.args.max_compensation_rad,
                    min(self.args.max_compensation_rad, self.integral_bias[index]),
                )
            command = []
            for index, (desired, measured) in enumerate(zip(target_joints, actual)):
                correction = (
                    self.args.outer_kp * (desired - measured) + self.integral_bias[index]
                )
                correction = max(
                    -self.args.max_compensation_rad,
                    min(self.args.max_compensation_rad, correction),
                )
                command.append(desired + correction)
            self.set_command_target(command)

            deadline = time.monotonic() + self.args.outer_update_sec
            while rclpy.ok() and time.monotonic() < deadline:
                rclpy.spin_once(self, timeout_sec=0.02)

            actual_tcp = self.lookup_tcp()
            tcp_error = math.sqrt(
                sum((actual_tcp[index] - target_tcp[index]) ** 2 for index in range(3))
            )
            if tcp_error <= self.args.convergence_tcp_m:
                stable_cycles += 1
                if stable_cycles >= self.args.convergence_cycles:
                    return
            else:
                stable_cycles = 0

    def execute(self, start: list[float], path: list[list[float]], target_tcp: list[float]) -> dict:
        forward = f"{self.arm_side}_forward_position_controller"
        if self.args.backend == "forward-position":
            ensure_loaded(forward)
        elif not is_active(f"{self.arm_side}_joint_trajectory_controller"):
            raise RuntimeError(f"{self.arm_side}_joint_trajectory_controller is not active")
        self.start_publisher(start)

        switched_to_forward = False
        try:
            if self.args.backend == "forward-position":
                switch_to_forward(self.arm_side)
                switched_to_forward = True
                if not is_active(forward):
                    raise RuntimeError(f"{forward} did not become active")

            previous = start
            for point in path:
                self.stream_segment(previous, point)
                previous = point
            self.set_command_target(path[-1])
            if self.args.backend == "forward-position":
                with self.command_lock:
                    self.feedback_enabled = True
                hold_deadline = time.monotonic() + self.args.hold_sec
                while rclpy.ok() and time.monotonic() < hold_deadline:
                    rclpy.spin_once(self, timeout_sec=0.02)
            else:
                self.settle_jtc_topic(path[-1], target_tcp)

            actual_joints = list(self.current_joints or [])
            actual_tcp = self.lookup_tcp()
            joint_error = max(
                abs(actual_joints[index] - path[-1][index])
                for index in range(len(self.joint_names))
            )
            tcp_error = math.sqrt(
                sum((actual_tcp[index] - target_tcp[index]) ** 2 for index in range(3))
            )
            result = {
                "target_tcp_xyz": target_tcp,
                "actual_tcp_xyz": actual_tcp,
                "tcp_error_m": tcp_error,
                "target_joints_rad": path[-1],
                "actual_joints_rad": actual_joints,
                "joint_error_rad": [
                    path[-1][index] - actual_joints[index]
                    for index in range(len(self.joint_names))
                ],
                "max_joint_error_rad": joint_error,
                "integral_bias_rad": list(self.integral_bias),
                "last_published_command_rad": self.last_published_command,
            }
            print(json.dumps(result, indent=2), flush=True)
            return result
        finally:
            if switched_to_forward:
                # Hold the measured pose while the controller manager hands position
                # ownership back to the trajectory controller.
                if self.current_joints is not None:
                    with self.command_lock:
                        self.feedback_enabled = False
                        self.integral_bias = [0.0] * len(self.joint_names)
                        self.command_target = list(self.current_joints)
                    time.sleep(0.15)
                switch_to_jtc(self.arm_side)
            self.stop_publisher()


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="EXPERIMENTAL bounded Cartesian streaming diagnostic; not for insertion."
    )
    parser.add_argument("--arm-side", choices=["right", "left"], default="right")
    parser.add_argument("--frame-id", default="openarm_body_link0")
    parser.add_argument("--target-link", default=None)
    parser.add_argument("--dx", type=float, default=0.0)
    parser.add_argument("--dy", type=float, default=0.0)
    parser.add_argument("--dz", type=float, default=0.0)
    parser.add_argument("--max-delta-m", type=float, default=0.012)
    parser.add_argument("--min-tcp-z", type=float, default=0.300)
    parser.add_argument("--max-step", type=float, default=0.002)
    parser.add_argument("--jump-threshold", type=float, default=2.0)
    parser.add_argument("--min-fraction", type=float, default=0.99)
    parser.add_argument("--max-joint-delta", type=float, default=0.12)
    parser.add_argument("--max-joint-speed", type=float, default=0.05)
    parser.add_argument("--min-segment-sec", type=float, default=0.10)
    parser.add_argument("--publish-hz", type=float, default=50.0)
    parser.add_argument("--hold-sec", type=float, default=5.0)
    parser.add_argument("--hold-current-only", action="store_true")
    parser.add_argument(
        "--backend",
        choices=["jtc-topic", "forward-position"],
        default="jtc-topic",
    )
    parser.add_argument("--command-horizon-sec", type=float, default=0.04)
    parser.add_argument("--outer-kp", type=float, default=0.30)
    parser.add_argument("--outer-ki", type=float, default=0.80)
    parser.add_argument("--max-compensation-rad", type=float, default=0.05)
    parser.add_argument("--outer-update-sec", type=float, default=0.40)
    parser.add_argument("--convergence-tcp-m", type=float, default=0.001)
    parser.add_argument("--convergence-cycles", type=int, default=2)
    parser.add_argument("--execute", action="store_true")
    parser.add_argument("--allow-execute", action="store_true")
    parser.add_argument("--output-json", type=Path, default=None)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    if args.execute and not args.allow_execute:
        raise SystemExit("--execute requires --allow-execute")
    if args.publish_hz < 20.0 or args.publish_hz > 200.0:
        raise SystemExit("--publish-hz must be within [20, 200]")
    if args.max_joint_speed <= 0.0 or args.max_joint_speed > 0.15:
        raise SystemExit("--max-joint-speed must be within (0, 0.15] rad/s")
    if args.outer_kp < 0.0 or args.outer_kp > 1.0:
        raise SystemExit("--outer-kp must be within [0, 1]")
    if args.outer_ki < 0.0 or args.outer_ki > 1.5:
        raise SystemExit("--outer-ki must be within [0, 1.5]")
    if args.max_compensation_rad <= 0.0 or args.max_compensation_rad > 0.06:
        raise SystemExit("--max-compensation-rad must be within (0, 0.06]")
    if args.outer_update_sec < 0.1 or args.outer_update_sec > 1.0:
        raise SystemExit("--outer-update-sec must be within [0.1, 1.0]")
    if args.convergence_tcp_m <= 0.0 or args.convergence_tcp_m > 0.005:
        raise SystemExit("--convergence-tcp-m must be within (0, 0.005]")
    if args.convergence_cycles < 1 or args.convergence_cycles > 10:
        raise SystemExit("--convergence-cycles must be within [1, 10]")

    rclpy.init()
    node = ForwardCartesianDelta(args)
    try:
        node.spin_until_ready()
        start, path, target_tcp = node.plan()
        if not args.execute:
            print("plan-only: no controller switch and no robot motion", flush=True)
            return 0
        result = node.execute(start, path, target_tcp)
        if args.output_json is not None:
            args.output_json.parent.mkdir(parents=True, exist_ok=True)
            args.output_json.write_text(
                json.dumps(result, ensure_ascii=False, indent=2) + "\n",
                encoding="utf-8",
            )
        return 0 if result["tcp_error_m"] <= 0.003 else 1
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == "__main__":
    raise SystemExit(main())
