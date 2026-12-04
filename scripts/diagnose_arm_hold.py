#!/usr/bin/env python3
from __future__ import annotations

import argparse
import math
import json
import time
import sys
from pathlib import Path

import rclpy
import tf2_ros
from control_msgs.msg import JointTrajectoryControllerState
from rclpy.node import Node
from sensor_msgs.msg import JointState

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))


def tracking_errors(kinematics, reference, feedback):
    import numpy as np
    from scipy.spatial.transform import Rotation
    values = np.asarray([reference, feedback], dtype=float)
    if values.shape != (2, 7) or not np.isfinite(values).all():
        raise ValueError("Expected finite seven-joint reference and feedback")
    target, actual = [kinematics.forward(q) for q in values]
    displacement = actual[:3, 3] - target[:3, 3]
    angle = Rotation.from_matrix(target[:3, :3].T @ actual[:3, :3]).magnitude()
    return {"translation_error_m": float(np.linalg.norm(displacement)),
            "rotation_error_deg": float(np.degrees(angle)),
            "feedback_minus_reference_m": displacement.tolist()}


class ArmHoldDiagnostic(Node):
    def __init__(self, arm_side: str, frame_id: str, target_link: str, duration: float) -> None:
        super().__init__("diagnose_arm_hold")
        self.arm_side = arm_side
        self.frame_id = frame_id
        self.target_link = target_link
        self.duration = duration
        self.joint_names = [f"openarm_{arm_side}_joint{i}" for i in range(1, 8)]
        self.latest_joints: list[float] | None = None
        self.latest_controller: JointTrajectoryControllerState | None = None
        self.controller_samples = []
        self.samples: list[tuple[float, list[float], tuple[float, float, float] | None]] = []

        self.tf_buffer = tf2_ros.Buffer()
        self.tf_listener = tf2_ros.TransformListener(self.tf_buffer, self)
        self.create_subscription(JointState, "/joint_states", self.on_joint_state, 10)
        self.create_subscription(
            JointTrajectoryControllerState,
            f"/{arm_side}_joint_trajectory_controller/controller_state",
            self.on_controller_state,
            10,
        )

    def on_joint_state(self, msg: JointState) -> None:
        positions = []
        for name in self.joint_names:
            try:
                positions.append(float(msg.position[msg.name.index(name)]))
            except ValueError:
                return
        self.latest_joints = positions

    def on_controller_state(self, msg: JointTrajectoryControllerState) -> None:
        self.latest_controller = msg
        reference = getattr(msg, "reference", None)
        feedback = getattr(msg, "feedback", None)
        if reference is None:
            reference = msg.desired
        if feedback is None:
            feedback = msg.actual
        if all(name in msg.joint_names for name in self.joint_names):
            indices = [msg.joint_names.index(name) for name in self.joint_names]
            if len(reference.positions) == len(msg.joint_names) and len(feedback.positions) == len(msg.joint_names):
                self.controller_samples.append({
                    "monotonic_sec": time.monotonic(),
                    "reference_rad": [reference.positions[i] for i in indices],
                    "feedback_rad": [feedback.positions[i] for i in indices],
                })

    def lookup_tcp(self) -> tuple[float, float, float] | None:
        try:
            transform = self.tf_buffer.lookup_transform(
                self.frame_id,
                self.target_link,
                rclpy.time.Time(),
                timeout=rclpy.duration.Duration(seconds=0.05),
            )
        except Exception:
            return None
        t = transform.transform.translation
        return (float(t.x), float(t.y), float(t.z))

    def run(self) -> bool:
        deadline = time.monotonic() + 3.0
        while rclpy.ok() and time.monotonic() < deadline:
            rclpy.spin_once(self, timeout_sec=0.05)
            if self.latest_joints is not None:
                break
        if self.latest_joints is None:
            self.get_logger().error("No /joint_states for requested arm")
            return False

        start = time.monotonic()
        next_sample = start
        while rclpy.ok() and time.monotonic() - start <= self.duration:
            rclpy.spin_once(self, timeout_sec=0.02)
            now = time.monotonic()
            if now >= next_sample and self.latest_joints is not None:
                self.samples.append((now - start, list(self.latest_joints), self.lookup_tcp()))
                next_sample = now + 0.2

        self.print_report()
        return True

    def print_report(self) -> None:
        if len(self.samples) < 2:
            print("Not enough samples.")
            return
        t0, j0, tcp0 = self.samples[0]
        t1, j1, tcp1 = self.samples[-1]
        deltas = [b - a for a, b in zip(j0, j1)]
        print(f"Hold diagnostic duration: {t1 - t0:.2f}s")
        print("Joint start deg:", [round(math.degrees(v), 3) for v in j0])
        print("Joint end deg  :", [round(math.degrees(v), 3) for v in j1])
        print("Joint drift deg:", [round(math.degrees(v), 3) for v in deltas])
        print(f"Max joint drift: {math.degrees(max(abs(v) for v in deltas)):.3f} deg")
        if tcp0 is not None and tcp1 is not None:
            tcp_delta = [b - a for a, b in zip(tcp0, tcp1)]
            print("TCP start m:", [round(v, 5) for v in tcp0])
            print("TCP end m  :", [round(v, 5) for v in tcp1])
            print("TCP drift m:", [round(v, 5) for v in tcp_delta])
        if self.controller_samples:
            desired = self.controller_samples[-1]["reference_rad"]
            actual = self.controller_samples[-1]["feedback_rad"]
            error = [a - d for d, a in zip(desired, actual)]
            print("Controller desired deg:", [round(math.degrees(v), 3) for v in desired])
            print("Controller actual deg :", [round(math.degrees(v), 3) for v in actual])
            print("Controller error deg  :", [round(math.degrees(v), 3) for v in error])
        else:
            print("WARNING: no usable controller feedback; tracking error unknown")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Read-only hold/drift diagnostic for an OpenArm arm.")
    parser.add_argument("--arm-side", choices=["left", "right"], default="right")
    parser.add_argument("--frame-id", default="openarm_body_link0")
    parser.add_argument("--target-link", default=None)
    parser.add_argument("--duration", type=float, default=8.0)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--urdf", type=Path, help="Model for optional TCP tracking assessment")
    parser.add_argument("--max-tcp-error-mm", type=float, default=3.0)
    parser.add_argument("--max-rotation-error-deg", type=float, default=2.0)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    if args.duration < 1 or not math.isfinite(args.duration):
        raise ValueError("duration must be finite and at least one second")
    if not all(math.isfinite(v) and v > 0 for v in
               [args.max_tcp_error_mm, args.max_rotation_error_deg]):
        raise ValueError("tracking tolerances must be finite and positive")
    target_link = args.target_link or f"openarm_{args.arm_side}_hand_tcp"
    rclpy.init()
    node = ArmHoldDiagnostic(args.arm_side, args.frame_id, target_link, args.duration)
    try:
        ok = node.run()
        assessment = None
        if args.urdf:
            from controllers.serial_chain_kinematics import SerialChainKinematics
            kin = SerialChainKinematics.from_urdf_file(
                args.urdf, args.arm_side, args.frame_id, target_link)
            recent = [s for s in node.controller_samples
                      if time.monotonic() - s["monotonic_sec"] <= 1.0]
            errors = [tracking_errors(kin, s["reference_rad"], s["feedback_rad"])
                      for s in recent]
            assessment = {"samples": len(errors), "passed": False}
            if errors:
                assessment.update(errors[-1])
                assessment["passed"] = all(
                    e["translation_error_m"] * 1000 <= args.max_tcp_error_mm
                    and e["rotation_error_deg"] <= args.max_rotation_error_deg
                    for e in errors)
            print("TCP tracking assessment:", json.dumps(assessment))
            ok = ok and assessment["passed"]
        if args.output:
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(json.dumps({"joint_names": node.joint_names,
                "controller_samples": node.controller_samples,
                "hold_samples": node.samples, "tracking_assessment": assessment}, indent=2) + "\n")
        return 0 if ok else 1
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == "__main__":
    raise SystemExit(main())
