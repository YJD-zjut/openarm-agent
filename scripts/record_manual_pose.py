#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

import rclpy
from rclpy.node import Node
from tf2_ros import Buffer, TransformException, TransformListener
import yaml


def quaternion_to_euler(x: float, y: float, z: float, w: float) -> tuple[float, float, float]:
    sinr_cosp = 2.0 * (w * x + y * z)
    cosr_cosp = 1.0 - 2.0 * (x * x + y * y)
    roll = math.atan2(sinr_cosp, cosr_cosp)

    sinp = 2.0 * (w * y - z * x)
    if abs(sinp) >= 1:
        pitch = math.copysign(math.pi / 2.0, sinp)
    else:
        pitch = math.asin(sinp)

    siny_cosp = 2.0 * (w * z + x * y)
    cosy_cosp = 1.0 - 2.0 * (y * y + z * z)
    yaw = math.atan2(siny_cosp, cosy_cosp)
    return roll, pitch, yaw


class PoseReader(Node):
    def __init__(self, base_frame: str, ee_frame: str):
        super().__init__("manual_pose_recorder")
        self.base_frame = base_frame
        self.ee_frame = ee_frame
        self.buffer = Buffer()
        self.listener = TransformListener(self.buffer, self)

    def read_pose(self, timeout_sec: float) -> list[float]:
        deadline = self.get_clock().now().nanoseconds / 1e9 + timeout_sec
        while rclpy.ok():
            try:
                transform = self.buffer.lookup_transform(
                    self.base_frame,
                    self.ee_frame,
                    rclpy.time.Time(),
                )
                t = transform.transform.translation
                r = transform.transform.rotation
                roll, pitch, yaw = quaternion_to_euler(r.x, r.y, r.z, r.w)
                return [t.x, t.y, t.z, roll, pitch, yaw]
            except TransformException:
                rclpy.spin_once(self, timeout_sec=0.1)
                if self.get_clock().now().nanoseconds / 1e9 > deadline:
                    raise RuntimeError(
                        f"Timed out reading transform {self.base_frame} -> {self.ee_frame}"
                    )
        raise RuntimeError("ROS shutdown before transform was available")


def parse_args():
    parser = argparse.ArgumentParser(description="Record or print a manual end-effector pose.")
    parser.add_argument("--name", required=True, help="Pose name to store, e.g. red_block_ready")
    parser.add_argument(
        "--output",
        default="/home/yjd/openarm_skill_graph_demo/config/teaching_points.yaml",
        help="YAML file to update.",
    )
    parser.add_argument("--arm-side", choices=["left", "right"], default="right")
    parser.add_argument("--base-frame", default="openarm_body_link0")
    parser.add_argument("--ee-frame", default=None)
    parser.add_argument("--timeout-sec", type=float, default=3.0)
    parser.add_argument(
        "--print-only",
        action="store_true",
        help="Print pose JSON to stdout without updating YAML.",
    )
    return parser.parse_args()


def load_yaml(path: Path) -> dict:
    if not path.exists():
        return {}
    content = yaml.safe_load(path.read_text(encoding="utf-8"))
    return content or {}


def save_yaml(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(yaml.safe_dump(payload, allow_unicode=True, sort_keys=False), encoding="utf-8")


def main() -> int:
    args = parse_args()
    ee_frame = args.ee_frame or ("openarm_left_hand" if args.arm_side == "left" else "openarm_right_hand")

    rclpy.init()
    node = PoseReader(args.base_frame, ee_frame)
    try:
        pose = node.read_pose(args.timeout_sec)
    finally:
        node.destroy_node()
        rclpy.shutdown()

    if args.print_only:
        print(
            json.dumps(
                {
                    "name": args.name,
                    "base_frame": args.base_frame,
                    "ee_frame": ee_frame,
                    "pose": pose,
                },
                ensure_ascii=False,
            )
        )
        return 0

    output_path = Path(args.output)
    payload = load_yaml(output_path)
    payload[args.name] = {
        "base_frame": args.base_frame,
        "ee_frame": ee_frame,
        "pose": pose,
    }
    save_yaml(output_path, payload)
    print(f"Saved {args.name} to {output_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
