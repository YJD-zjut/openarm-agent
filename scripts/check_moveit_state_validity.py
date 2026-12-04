#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

import rclpy
from moveit_msgs.msg import RobotState
from moveit_msgs.srv import GetStateValidity
from rclpy.node import Node
from sensor_msgs.msg import JointState


class StateValidityProbe(Node):
    def __init__(self, arm_side: str) -> None:
        super().__init__("check_moveit_state_validity")
        self.arm_side = arm_side
        self.group_name = f"{arm_side}_arm"
        self.joint_names = [
            f"openarm_{arm_side}_joint1",
            f"openarm_{arm_side}_joint2",
            f"openarm_{arm_side}_joint3",
            f"openarm_{arm_side}_joint4",
            f"openarm_{arm_side}_joint5",
            f"openarm_{arm_side}_joint6",
            f"openarm_{arm_side}_joint7",
        ]
        self.current: list[float] | None = None
        self.latest_joint_state: JointState | None = None
        self.create_subscription(JointState, "/joint_states", self.on_joint_state, 10)
        self.client = self.create_client(GetStateValidity, "/check_state_validity")

    def on_joint_state(self, msg: JointState) -> None:
        self.latest_joint_state = msg
        positions = []
        for name in self.joint_names:
            if name not in msg.name:
                return
            positions.append(float(msg.position[msg.name.index(name)]))
        self.current = positions

    def wait_for_current(self, timeout_sec: float = 3.0) -> list[float]:
        deadline = time.monotonic() + timeout_sec
        while rclpy.ok() and time.monotonic() < deadline:
            rclpy.spin_once(self, timeout_sec=0.1)
            if self.current is not None:
                return self.current
        raise RuntimeError("Timed out waiting for /joint_states")

    def check(self, joints: list[float]):
        if self.latest_joint_state is None:
            raise RuntimeError("No complete /joint_states message")
        names = list(self.latest_joint_state.name)
        positions = [float(v) for v in self.latest_joint_state.position]
        for name, value in zip(self.joint_names, joints):
            positions[names.index(name)] = float(value)

        state = RobotState()
        state.joint_state.name = names
        state.joint_state.position = positions
        state.is_diff = False

        request = GetStateValidity.Request()
        request.robot_state = state
        request.group_name = self.group_name
        future = self.client.call_async(request)
        rclpy.spin_until_future_complete(self, future, timeout_sec=5.0)
        if not future.done() or future.result() is None:
            raise RuntimeError("Timed out waiting for /check_state_validity result")
        return future.result()

    def run(self, trajectory: Path | None = None) -> bool:
        if not self.client.wait_for_service(timeout_sec=5.0):
            raise RuntimeError("Cannot connect to /check_state_validity")
        joints = self.wait_for_current()

        if trajectory is not None:
            payload = json.loads(trajectory.read_text(encoding="utf-8"))
            if payload.get("arm_side") != self.arm_side or payload.get("joint_names") != self.joint_names:
                raise ValueError("trajectory arm or joint order does not match")
            points = payload.get("points", [])
            if len(points) < 2:
                raise ValueError("trajectory must contain at least two points")
            invalid = []
            for index, point in enumerate(points):
                response = self.check(point["positions_rad"])
                if not response.valid:
                    invalid.append({
                        "index": index,
                        "contacts": [
                            f"{contact.contact_body_1}<->{contact.contact_body_2}"
                            for contact in response.contacts[:10]
                        ],
                    })
            print(f"trajectory_points: {len(points)}")
            print(f"invalid_points: {json.dumps(invalid)}")
            return not invalid

        response = self.check(joints)
        print(f"valid: {response.valid}")
        print("joints_rad:", [round(v, 4) for v in joints])
        print("contacts:", len(response.contacts))
        for contact in response.contacts[:20]:
            print(
                f"- {contact.contact_body_1} <-> {contact.contact_body_2} "
                f"depth={contact.depth:.5f}"
            )
        return bool(response.valid)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--arm-side", choices=["left", "right"], default="right")
    parser.add_argument("--trajectory", type=Path, help="Validate every point in a saved plan")
    args = parser.parse_args()
    rclpy.init()
    node = StateValidityProbe(args.arm_side)
    try:
        return 0 if node.run(args.trajectory) else 1
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == "__main__":
    raise SystemExit(main())
