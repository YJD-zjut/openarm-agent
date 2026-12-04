#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json

import rclpy
from rclpy.node import Node
from sensor_msgs.msg import JointState


class JointStateReader(Node):
    def __init__(self, arm_side: str):
        super().__init__("current_joint_state_reader")
        self.arm_side = arm_side
        prefix = "openarm_left_" if arm_side == "left" else "openarm_right_"
        self.joint_names = [f"{prefix}joint{i}" for i in range(1, 8)]
        self.current_joints: list[float] | None = None
        self.create_subscription(JointState, "/joint_states", self._on_joint_state, 10)

    def _on_joint_state(self, msg: JointState) -> None:
        joints = []
        for joint_name in self.joint_names:
            try:
                idx = msg.name.index(joint_name)
            except ValueError:
                return
            joints.append(float(msg.position[idx]))
        self.current_joints = joints

    def read(self, timeout_sec: float) -> list[float]:
        deadline = self.get_clock().now().nanoseconds / 1e9 + timeout_sec
        while rclpy.ok():
            rclpy.spin_once(self, timeout_sec=0.1)
            if self.current_joints is not None:
                return list(self.current_joints)
            if self.get_clock().now().nanoseconds / 1e9 > deadline:
                raise RuntimeError("Timed out waiting for /joint_states")
        raise RuntimeError("ROS shutdown before /joint_states was received")


def parse_args():
    parser = argparse.ArgumentParser(description="Read current OpenArm joint state and print JSON.")
    parser.add_argument("--arm-side", choices=["left", "right"], default="right")
    parser.add_argument("--timeout-sec", type=float, default=2.0)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    rclpy.init()
    node = JointStateReader(args.arm_side)
    try:
        joints = node.read(args.timeout_sec)
        print(json.dumps({"arm_side": args.arm_side, "joints": joints}))
        return 0
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == "__main__":
    raise SystemExit(main())
