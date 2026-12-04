#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import time

import rclpy
import tf2_ros
from rclpy.node import Node


class TfPoseReader(Node):
    def __init__(self, base_frame: str, target_link: str) -> None:
        super().__init__("read_tf_pose")
        self.base_frame = base_frame
        self.target_link = target_link
        self.buffer = tf2_ros.Buffer()
        self.listener = tf2_ros.TransformListener(self.buffer, self)

    def read(self, timeout_sec: float) -> dict:
        deadline = time.monotonic() + timeout_sec
        while rclpy.ok() and time.monotonic() < deadline:
            rclpy.spin_once(self, timeout_sec=0.05)
            try:
                transform = self.buffer.lookup_transform(
                    self.base_frame,
                    self.target_link,
                    rclpy.time.Time(),
                    timeout=rclpy.duration.Duration(seconds=0.1),
                )
                t = transform.transform.translation
                q = transform.transform.rotation
                return {
                    "base_frame": self.base_frame,
                    "target_link": self.target_link,
                    "translation_xyz": [float(t.x), float(t.y), float(t.z)],
                    "quaternion_xyzw": [float(q.x), float(q.y), float(q.z), float(q.w)],
                }
            except Exception:
                pass
        raise RuntimeError(f"Timed out reading TF {self.base_frame} -> {self.target_link}")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-frame", default="openarm_body_link0")
    parser.add_argument("--target-link", default="openarm_right_hand_tcp")
    parser.add_argument("--timeout", type=float, default=3.0)
    args = parser.parse_args()

    rclpy.init()
    node = TfPoseReader(args.base_frame, args.target_link)
    try:
        print(json.dumps(node.read(args.timeout)))
        return 0
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == "__main__":
    raise SystemExit(main())
