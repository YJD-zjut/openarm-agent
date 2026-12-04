#!/usr/bin/env python3
from __future__ import annotations

import argparse
import math
import select
import sys
import termios
import time
import tty
from pathlib import Path

import numpy as np
import rclpy
import yaml
from builtin_interfaces.msg import Duration
from rclpy.node import Node
from scipy.spatial.transform import Rotation
from sensor_msgs.msg import JointState
from trajectory_msgs.msg import JointTrajectory, JointTrajectoryPoint


REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))

from src.controllers.cartesian_servo import CartesianServoPolicy, ServoConfig  # noqa: E402
from src.controllers.leader_follower_mapping import (  # noqa: E402
    LeaderFollowerMapper,
)
from src.controllers.serial_chain_kinematics import SerialChainKinematics  # noqa: E402
from src.controllers.ros2_control_cli import ensure_controller_loaded, switch_controllers  # noqa: E402


def set_duration(message: Duration, seconds: float) -> None:
    message.sec = int(math.floor(seconds))
    message.nanosec = int(round((seconds - message.sec) * 1e9))


class TerminalKeys:
    def __enter__(self):
        self.fd = sys.stdin.fileno()
        self.old = termios.tcgetattr(self.fd)
        tty.setcbreak(self.fd)
        return self

    def __exit__(self, *_args):
        termios.tcsetattr(self.fd, termios.TCSADRAIN, self.old)

    def poll(self) -> str | None:
        readable, _, _ = select.select([sys.stdin], [], [], 0.0)
        return sys.stdin.read(1) if readable else None


class TcpLeaderFollower(Node):
    def __init__(self, args: argparse.Namespace, cfg: dict) -> None:
        super().__init__("tcp_leader_follower")
        self.args = args
        self.cfg = cfg
        self.left_names = [f"openarm_left_joint{i}" for i in range(1, 8)]
        self.right_names = [f"openarm_right_joint{i}" for i in range(1, 8)]
        self.normal_controller = "right_joint_trajectory_controller"
        self.servo_controller = f"right_{cfg['controller_suffix']}"
        self.left_joints: np.ndarray | None = None
        self.right_joints: np.ndarray | None = None
        self.left_gripper: float | None = None
        self.right_gripper: float | None = None
        self.last_state_time = 0.0
        self.active = False
        self.faulted = False
        self.start_left_tcp: np.ndarray | None = None
        self.start_right_tcp: np.ndarray | None = None
        self.mapper = LeaderFollowerMapper(np.asarray(cfg["reflection_matrix"], dtype=np.float64))
        self.create_subscription(JointState, "/joint_states", self._on_joint_state, 30)
        self.publisher = self.create_publisher(
            JointTrajectory,
            f"/{self.servo_controller}/joint_trajectory",
            10,
        )
        self.left_kin = SerialChainKinematics.from_urdf_file(
            cfg["urdf_path"], "left", cfg["base_frame"], "openarm_left_hand_tcp"
        )
        self.right_kin = SerialChainKinematics.from_urdf_file(
            cfg["urdf_path"], "right", cfg["base_frame"], "openarm_right_hand_tcp"
        )
        self.policy = CartesianServoPolicy(
            self.right_kin,
            ServoConfig(
                linear_gain=float(cfg["linear_gain"]),
                angular_gain=float(cfg["angular_gain"]),
                max_linear_speed_mps=float(cfg["max_linear_speed_mps"]),
                max_angular_speed_radps=float(cfg["max_angular_speed_radps"]),
                max_joint_speed_radps=float(cfg["max_joint_speed_radps"]),
                damping=float(cfg["damping"]),
                position_tolerance_m=0.0008,
                orientation_tolerance_rad=0.015,
                minimum_singular_value=float(cfg["minimum_singular_value"]),
            ),
        )

    def _on_joint_state(self, message: JointState) -> None:
        by_name = {name: index for index, name in enumerate(message.name)}
        if any(name not in by_name for name in self.left_names + self.right_names):
            return
        self.left_joints = np.asarray(
            [message.position[by_name[name]] for name in self.left_names], dtype=np.float64
        )
        self.right_joints = np.asarray(
            [message.position[by_name[name]] for name in self.right_names], dtype=np.float64
        )
        self.left_gripper = float(message.position[by_name["openarm_left_finger_joint1"]]) if "openarm_left_finger_joint1" in by_name else None
        self.right_gripper = float(message.position[by_name["openarm_right_finger_joint1"]]) if "openarm_right_finger_joint1" in by_name else None
        self.last_state_time = time.monotonic()

    def current_poses(self) -> tuple[np.ndarray, np.ndarray]:
        if self.left_joints is None or self.right_joints is None:
            raise RuntimeError("Complete bimanual /joint_states not available")
        return self.left_kin.forward(self.left_joints), self.right_kin.forward(self.right_joints)

    def wait_for_state(self, timeout: float = 4.0) -> None:
        deadline = time.monotonic() + timeout
        while rclpy.ok() and time.monotonic() < deadline:
            rclpy.spin_once(self, timeout_sec=0.05)
            if self.left_joints is not None and self.right_joints is not None:
                if time.monotonic() - self.last_state_time <= float(self.cfg["state_timeout_sec"]):
                    return
        raise RuntimeError("Timed out waiting for fresh left and right joint states")

    def capture_anchor(self) -> None:
        self.wait_for_state()
        left, right = self.current_poses()
        self.start_left_tcp = left.copy()
        self.start_right_tcp = right.copy()
        self.mapper.reset(left, right)
        print(
            "anchor captured: "
            f"left_tcp={np.round(left[:3, 3], 4).tolist()} "
            f"right_tcp={np.round(right[:3, 3], 4).tolist()}",
            flush=True,
        )

    def set_active(self, active: bool) -> None:
        if active == self.active:
            return
        if active:
            if self.faulted:
                raise RuntimeError("Follower is fault-locked; press r while paused to re-anchor")
            self.capture_anchor()
            ensure_controller_loaded(self.servo_controller)
            switch_controllers(self.normal_controller, self.servo_controller)
            self.active = True
            print("FOLLOW ACTIVE; press t to pause, r to re-anchor, q to quit", flush=True)
            return

        if self.right_joints is not None:
            self.publish_hold(self.right_joints)
            time.sleep(float(self.cfg["watchdog_stop_sec"]) + 0.05)
        switch_controllers(self.servo_controller, self.normal_controller)
        self.active = False
        print("FOLLOW PAUSED; right JTC restored", flush=True)

    def clear_fault_and_reanchor(self) -> None:
        if self.active:
            raise RuntimeError("Pause follower before re-anchoring")
        self.capture_anchor()
        self.faulted = False
        print("Fault cleared; new leader/follower anchor captured", flush=True)

    def publish_hold(self, joints: np.ndarray) -> None:
        trajectory = JointTrajectory()
        trajectory.joint_names = list(self.right_names)
        point = JointTrajectoryPoint()
        point.positions = joints.tolist()
        point.velocities = [0.0] * len(self.right_names)
        set_duration(point.time_from_start, 0.12)
        trajectory.points = [point]
        self.publisher.publish(trajectory)

    def publish_segment(self, command, joints: np.ndarray) -> None:
        horizon = float(self.cfg["command_horizon_sec"])
        stop_time = float(self.cfg["watchdog_stop_sec"])
        qdot = command.joint_velocity
        first_target = joints + qdot * horizon
        stop_target = first_target + qdot * (stop_time - horizon) * 0.5
        margin = float(self.cfg["joint_limit_margin_rad"])
        for label, target in (("command", first_target), ("watchdog", stop_target)):
            lower = self.right_kin.lower_bounds + margin
            upper = self.right_kin.upper_bounds - margin
            invalid = np.flatnonzero((target < lower) | (target > upper))
            if invalid.size:
                index = int(invalid[0])
                raise RuntimeError(
                    f"Follower {label} target violates right_joint{index + 1} margin: "
                    f"current={joints[index]:+.4f}, target={target[index]:+.4f}, "
                    f"allowed=[{lower[index]:+.4f}, {upper[index]:+.4f}] rad"
                )

        trajectory = JointTrajectory()
        trajectory.joint_names = list(self.right_names)
        move = JointTrajectoryPoint()
        move.positions = first_target.tolist()
        move.velocities = qdot.tolist()
        set_duration(move.time_from_start, horizon)
        stop = JointTrajectoryPoint()
        stop.positions = stop_target.tolist()
        stop.velocities = [0.0] * len(self.right_names)
        set_duration(stop.time_from_start, stop_time)
        trajectory.points = [move, stop]
        self.publisher.publish(trajectory)

    def mapped_target(self, left: np.ndarray, right: np.ndarray) -> np.ndarray:
        assert self.start_left_tcp is not None and self.start_right_tcp is not None
        target = self.mapper.target(left, right)
        if float(target[2, 3]) < float(self.cfg["minimum_tcp_z_m"]):
            raise RuntimeError(
                f"Mapped target TCP z={target[2, 3]:.3f}m is below "
                f"the {self.cfg['minimum_tcp_z_m']:.3f}m floor"
            )
        return target

    def cycle(self) -> None:
        rclpy.spin_once(self, timeout_sec=0.0)
        now = time.monotonic()
        if self.left_joints is None or self.right_joints is None:
            return
        if now - self.last_state_time > float(self.cfg["state_timeout_sec"]):
            if self.active:
                print("Joint state timed out; pausing follower", flush=True)
                self.set_active(False)
            return
        left, right = self.current_poses()
        try:
            target = self.mapped_target(left, right)
        except (RuntimeError, ValueError) as exc:
            if self.active:
                raise
            raw_target = self.mapper.target(left, right)
            displacement = np.round(
                (raw_target[:3, 3] - self.start_right_tcp[:3, 3]) * 1000, 1
            ).tolist()
            print(
                f"\r{'EXEC PAUSED' if self.args.execute else 'SHADOW ONLY'} | "
                f"REJECTED delta_mm={displacement} reason={exc}   ",
                end="",
                flush=True,
            )
            return
        command = self.policy.compute(self.right_joints, target)
        right_actual = self.right_kin.forward(self.right_joints)
        right_delta_mm = np.round(
            (right_actual[:3, 3] - self.start_right_tcp[:3, 3]) * 1000, 1
        ).tolist()
        print(
            f"\r{'FOLLOW' if self.active else ('EXEC READY' if self.args.execute else 'SHADOW')} "
            f"target_delta_mm={np.round((target[:3, 3] - self.start_right_tcp[:3, 3]) * 1000, 1).tolist()} "
            f"actual_delta_mm={right_delta_mm} "
            f"error_mm={command.position_error_norm * 1000:.1f} "
            f"ori_error_deg={math.degrees(command.orientation_error_norm):.1f} "
            f"cmd_qdot_max={float(np.max(np.abs(command.joint_velocity))):.3f}rad/s   ",
            end="",
            flush=True,
        )
        if self.active:
            if self.policy.converged(command):
                self.publish_hold(self.right_joints)
            else:
                self.publish_segment(command, self.right_joints)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="TCP delta leader-follower; shadow mode by default.")
    parser.add_argument("--config", type=Path, default=REPO_ROOT / "config" / "leader_follower.yaml")
    parser.add_argument("--execute", action="store_true", help="Permit robot commands; config must also enable execution")
    parser.add_argument("--allow-execute", action="store_true", help="Explicit second opt-in for robot commands")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    cfg = (yaml.safe_load(args.config.read_text(encoding="utf-8")) or {}).get("leader_follower", {})
    if not args.execute and args.allow_execute:
        raise SystemExit("--allow-execute requires --execute")
    if args.execute and (not args.allow_execute or not bool(cfg.get("enabled", False))):
        raise SystemExit("Execution requires --execute, --allow-execute, and enabled: true in config/leader_follower.yaml")
    if args.execute and not sys.stdin.isatty():
        raise SystemExit("Execution requires an interactive terminal for pause/quit controls")

    rclpy.init()
    node = TcpLeaderFollower(args, cfg)
    try:
        node.wait_for_state()
        node.capture_anchor()
        if args.execute:
            print("MODE: EXECUTION ARMED; right arm stays still until lowercase t", flush=True)
            print("t start/pause | r re-anchor while paused | q quit", flush=True)
        else:
            print("MODE: SHADOW ONLY; this process cannot move the right arm", flush=True)
            print("Ctrl-C quits. Restart to capture a new anchor.", flush=True)
        period = 1.0 / float(cfg["publish_rate_hz"])
        with (TerminalKeys() if args.execute else _NullContext()) as keys:
            while rclpy.ok():
                tick = time.monotonic()
                try:
                    if args.execute:
                        key = keys.poll()
                        if key == "q":
                            break
                        if key == "r" and not node.active:
                            node.clear_fault_and_reanchor()
                        if key == "t":
                            node.set_active(not node.active)
                    node.cycle()
                except Exception as exc:
                    print(f"\nFollower stopped: {exc}", flush=True)
                    node.faulted = True
                    if node.active:
                        try:
                            node.set_active(False)
                        except Exception as stop_exc:
                            print(f"Failed to restore right JTC: {stop_exc}", flush=True)
                            raise
                    if not args.execute:
                        break
                remaining = period - (time.monotonic() - tick)
                if remaining > 0.0:
                    time.sleep(remaining)
    finally:
        if node.active:
            node.set_active(False)
        print("", flush=True)
        node.destroy_node()
        rclpy.shutdown()
    return 0


class _NullContext:
    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False


if __name__ == "__main__":
    raise SystemExit(main())
