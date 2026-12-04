#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import math
import sys
import time
from datetime import datetime
from pathlib import Path

import numpy as np
import rclpy
import yaml
from builtin_interfaces.msg import Duration
from control_msgs.msg import JointTrajectoryControllerState
from rclpy.node import Node
from sensor_msgs.msg import JointState
from trajectory_msgs.msg import JointTrajectory, JointTrajectoryPoint


REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))

from src.controllers import SerialChainKinematics  # noqa: E402
from src.controllers.ros2_control_cli import (  # noqa: E402
    ensure_controller_loaded,
    switch_controllers,
)


def set_duration(message: Duration, seconds: float) -> None:
    whole = int(math.floor(seconds))
    message.sec = whole
    message.nanosec = int(round((seconds - whole) * 1e9))


class JointBreakawayIdentifier(Node):
    def __init__(self, args: argparse.Namespace, config: dict) -> None:
        super().__init__("identify_joint_breakaway")
        self.args = args
        self.config = config
        self.arm_side = args.arm_side
        self.joint_names = [
            f"openarm_{self.arm_side}_joint{index}" for index in range(1, 8)
        ]
        self.normal_controller = f"{self.arm_side}_joint_trajectory_controller"
        suffix = str(config["controller_suffix"])
        self.servo_controller = f"{self.arm_side}_{suffix}"
        self.current_joints: np.ndarray | None = None
        self.last_joint_state_time = 0.0
        self.controller_output_positions: np.ndarray | None = None
        self.controller_output_velocities: np.ndarray | None = None
        self.create_subscription(JointState, "/joint_states", self._on_joint_state, 50)
        self.create_subscription(
            JointTrajectoryControllerState,
            f"/{self.servo_controller}/controller_state",
            self._on_controller_state,
            50,
        )
        self.publisher = self.create_publisher(
            JointTrajectory,
            f"/{self.servo_controller}/joint_trajectory",
            10,
        )
        self.kinematics = SerialChainKinematics.from_urdf_file(
            config["urdf_path"],
            arm_side=self.arm_side,
            base_link=config["base_frame"],
            tip_link=f"openarm_{self.arm_side}_hand_tcp",
        )
        self.switched = False

    def _on_joint_state(self, message: JointState) -> None:
        index_by_name = {name: index for index, name in enumerate(message.name)}
        values: list[float] = []
        for name in self.joint_names:
            index = index_by_name.get(name)
            if index is None or index >= len(message.position):
                return
            values.append(float(message.position[index]))
        self.current_joints = np.asarray(values, dtype=np.float64)
        self.last_joint_state_time = time.monotonic()

    def _on_controller_state(
        self,
        message: JointTrajectoryControllerState,
    ) -> None:
        if list(message.joint_names) != self.joint_names:
            return
        if message.output.positions:
            self.controller_output_positions = np.asarray(
                message.output.positions,
                dtype=np.float64,
            )
        if message.output.velocities:
            self.controller_output_velocities = np.asarray(
                message.output.velocities,
                dtype=np.float64,
            )

    def spin_for(self, duration_sec: float) -> None:
        deadline = time.monotonic() + duration_sec
        while rclpy.ok() and time.monotonic() < deadline:
            rclpy.spin_once(self, timeout_sec=0.02)

    def wait_for_joint_state(self, timeout_sec: float = 3.0) -> np.ndarray:
        deadline = time.monotonic() + timeout_sec
        while rclpy.ok() and time.monotonic() < deadline:
            rclpy.spin_once(self, timeout_sec=0.05)
            if self.current_joints is not None:
                return self.current_joints.copy()
        raise RuntimeError("Timed out waiting for complete /joint_states")

    def publish_target(
        self,
        start: np.ndarray,
        target: np.ndarray,
        duration_sec: float,
    ) -> None:
        trajectory = JointTrajectory()
        trajectory.joint_names = list(self.joint_names)
        start_point = JointTrajectoryPoint()
        start_point.positions = start.tolist()
        start_point.velocities = [0.0] * len(self.joint_names)
        set_duration(start_point.time_from_start, 0.05)
        target_point = JointTrajectoryPoint()
        target_point.positions = target.tolist()
        target_point.velocities = [0.0] * len(self.joint_names)
        set_duration(target_point.time_from_start, duration_sec)
        hold_point = JointTrajectoryPoint()
        hold_point.positions = target.tolist()
        hold_point.velocities = [0.0] * len(self.joint_names)
        set_duration(
            hold_point.time_from_start,
            duration_sec + self.args.hold_sec,
        )
        trajectory.points = [start_point, target_point, hold_point]
        self.publisher.publish(trajectory)

    def hold_measured(self) -> None:
        if self.current_joints is None:
            return
        measured = self.current_joints.copy()
        self.publish_target(measured, measured, 0.12)
        self.spin_for(0.2)

    def switch_to_servo(self) -> None:
        ensure_controller_loaded(self.servo_controller)
        switch_controllers(self.normal_controller, self.servo_controller)
        self.switched = True
        self.spin_for(0.25)

    def switch_to_normal(self) -> None:
        if not self.switched:
            return
        switch_controllers(self.servo_controller, self.normal_controller)
        self.switched = False

    def check_safety(
        self,
        original_joints: np.ndarray,
        original_tcp: np.ndarray,
    ) -> None:
        if self.current_joints is None:
            raise RuntimeError("Joint state missing during identification")
        current_tcp = self.kinematics.forward(self.current_joints)[:3, 3]
        if float(current_tcp[2]) < self.args.minimum_tcp_z:
            raise RuntimeError("TCP crossed the configured minimum height")
        if float(np.linalg.norm(current_tcp - original_tcp)) > self.args.max_tcp_travel:
            raise RuntimeError("TCP left the configured identification envelope")
        if float(np.max(np.abs(self.current_joints - original_joints))) > self.args.max_total_joint_travel:
            raise RuntimeError("Joint state left the configured identification envelope")

    def run_trial(
        self,
        joint_index: int,
        signed_amplitude: float,
        original_joints: np.ndarray,
        original_tcp: np.ndarray,
    ) -> dict:
        before = self.wait_for_joint_state()
        before_tcp = self.kinematics.forward(before)[:3, 3]
        target = before.copy()
        target[joint_index] += signed_amplitude
        if not self.kinematics.within_limits(
            target,
            float(self.config["joint_limit_margin_rad"]),
        ):
            raise RuntimeError(f"Joint {joint_index + 1} pulse approaches a joint limit")

        self.controller_output_positions = None
        self.controller_output_velocities = None
        self.publish_target(before, target, self.args.pulse_duration)
        self.spin_for(self.args.pulse_duration + self.args.hold_sec + self.args.settle_sec)
        after = self.wait_for_joint_state()
        after_tcp = self.kinematics.forward(after)[:3, 3]
        self.check_safety(original_joints, original_tcp)

        actual_delta = after - before
        result = {
            "joint_index": joint_index + 1,
            "direction": 1 if signed_amplitude > 0.0 else -1,
            "command_amplitude_rad": abs(signed_amplitude),
            "actual_joint_delta_rad": float(actual_delta[joint_index]),
            "all_joint_delta_rad": actual_delta.tolist(),
            "max_cross_joint_delta_rad": float(
                np.max(np.abs(np.delete(actual_delta, joint_index)))
            ),
            "tcp_delta_m": (after_tcp - before_tcp).tolist(),
            "tcp_delta_norm_m": float(np.linalg.norm(after_tcp - before_tcp)),
            "controller_final_output_delta_rad": (
                None
                if self.controller_output_positions is None
                else (self.controller_output_positions - before).tolist()
            ),
            "controller_final_output_velocity_radps": (
                None
                if self.controller_output_velocities is None
                else self.controller_output_velocities.tolist()
            ),
        }

        self.publish_target(after, before, self.args.return_duration)
        self.spin_for(self.args.return_duration + self.args.hold_sec + self.args.settle_sec)
        returned = self.wait_for_joint_state()
        result["return_residual_rad"] = (returned - before).tolist()
        self.check_safety(original_joints, original_tcp)
        print(
            f"joint={joint_index + 1} direction={result['direction']:+d} "
            f"command={abs(signed_amplitude):.4f}rad "
            f"actual={result['actual_joint_delta_rad']:+.6f}rad "
            f"tcp={result['tcp_delta_norm_m'] * 1000.0:.3f}mm",
            flush=True,
        )
        return result

    def run(self) -> dict:
        original_joints = self.wait_for_joint_state()
        original_transform = self.kinematics.forward(original_joints)
        original_tcp = original_transform[:3, 3]
        planned_trials = [
            (joint_index, direction * amplitude)
            for joint_index in self.args.joint_indices
            for amplitude in self.args.amplitudes
            for direction in self.args.directions
        ]
        print(
            f"plan: arm={self.arm_side} joints={[index + 1 for index in self.args.joint_indices]} "
            f"amplitudes={self.args.amplitudes} directions={self.args.directions} "
            f"trials={len(planned_trials)} start_tcp={np.round(original_tcp, 6).tolist()}",
            flush=True,
        )
        if not self.args.execute:
            return {"mode": "plan_only", "trial_count": len(planned_trials)}

        trials: list[dict] = []
        self.switch_to_servo()
        try:
            for joint_index, signed_amplitude in planned_trials:
                trials.append(
                    self.run_trial(
                        joint_index,
                        signed_amplitude,
                        original_joints,
                        original_tcp,
                    )
                )
        finally:
            self.hold_measured()
            self.switch_to_normal()

        payload = {
            "schema_version": 1,
            "created_at": datetime.now().astimezone().isoformat(timespec="seconds"),
            "arm_side": self.arm_side,
            "start_joints_rad": original_joints.tolist(),
            "start_tcp_xyz_m": original_tcp.tolist(),
            "pulse_duration_sec": self.args.pulse_duration,
            "trials": trials,
        }
        return payload


def parse_joint_indices(raw: str) -> list[int]:
    values = [int(value.strip()) for value in raw.split(",") if value.strip()]
    if not values or any(value < 1 or value > 7 for value in values):
        raise argparse.ArgumentTypeError("Joint indices must be comma-separated values in [1, 7]")
    return [value - 1 for value in values]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Identify direction-dependent real joint breakaway with bounded pulses."
    )
    parser.add_argument("--arm-side", choices=["left", "right"], default="right")
    parser.add_argument(
        "--joints",
        dest="joint_indices",
        type=parse_joint_indices,
        default=parse_joint_indices("1,4,6,7"),
    )
    parser.add_argument("--amplitudes", type=float, nargs="+", default=[0.002, 0.004, 0.006])
    parser.add_argument("--directions", type=int, nargs="+", choices=[-1, 1], default=[1, -1])
    parser.add_argument("--pulse-duration", type=float, default=0.45)
    parser.add_argument("--return-duration", type=float, default=0.55)
    parser.add_argument("--hold-sec", type=float, default=0.15)
    parser.add_argument("--settle-sec", type=float, default=0.20)
    parser.add_argument("--maximum-amplitude", type=float, default=0.012)
    parser.add_argument("--minimum-tcp-z", type=float, default=0.050)
    parser.add_argument("--max-tcp-travel", type=float, default=0.015)
    parser.add_argument("--max-total-joint-travel", type=float, default=0.030)
    parser.add_argument(
        "--config",
        type=Path,
        default=REPO_ROOT / "config" / "cartesian_servo.yaml",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=REPO_ROOT / "logs" / "joint_breakaway_latest.json",
    )
    parser.add_argument("--execute", action="store_true")
    parser.add_argument("--allow-execute", action="store_true")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    if args.execute and not args.allow_execute:
        raise SystemExit("--execute requires --allow-execute")
    if any(amplitude <= 0.0 or amplitude > args.maximum_amplitude for amplitude in args.amplitudes):
        raise SystemExit("Every amplitude must be within (0, maximum-amplitude]")
    if args.pulse_duration < 0.25 or args.return_duration < 0.25:
        raise SystemExit("Pulse and return durations must be at least 0.25 seconds")

    config = yaml.safe_load(args.config.read_text(encoding="utf-8"))["cartesian_servo"]
    rclpy.init()
    node = JointBreakawayIdentifier(args, config)
    try:
        payload = node.run()
        if args.execute:
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(
                json.dumps(payload, indent=2) + "\n",
                encoding="utf-8",
            )
            print(f"saved={args.output}", flush=True)
        return 0
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == "__main__":
    raise SystemExit(main())
