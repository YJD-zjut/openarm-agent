#!/usr/bin/env python3
"""Read ROS joint states/FK and expose snapshots on localhost for LeRobot Python."""

from __future__ import annotations

import argparse
import json
import socket
import threading
import time
from pathlib import Path

import rclpy
from rclpy.node import Node
from sensor_msgs.msg import JointState

from src.controllers.serial_chain_kinematics import SerialChainKinematics


class RosStateBridge(Node):
    def __init__(self, args: argparse.Namespace) -> None:
        super().__init__("lerobot_ros_state_bridge")
        self._lock = threading.Lock()
        self._snapshot: dict | None = None
        self._last_receive = 0.0
        self.left_kinematics = SerialChainKinematics.from_urdf_file(
            args.urdf, "left", args.base_link, "openarm_left_hand_tcp"
        )
        self.right_kinematics = SerialChainKinematics.from_urdf_file(
            args.urdf, "right", args.base_link, "openarm_right_hand_tcp"
        )
        self.create_subscription(JointState, args.topic, self._on_joint_state, 30)
        self._stop = threading.Event()
        self._server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self._server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self._server.bind(("127.0.0.1", args.port))
        self._server.listen(1)
        self._server.settimeout(0.5)
        self._thread = threading.Thread(target=self._serve, daemon=True)
        self._thread.start()
        self.get_logger().info(
            f"Read-only bridge listening on 127.0.0.1:{args.port}; no command publishers created"
        )

    def _on_joint_state(self, message: JointState) -> None:
        values = dict(zip(message.name, message.position))
        left_names = [f"openarm_left_joint{i}" for i in range(1, 8)]
        right_names = [f"openarm_right_joint{i}" for i in range(1, 8)]
        if any(name not in values for name in left_names + right_names):
            return
        left = [float(values[name]) for name in left_names]
        right = [float(values[name]) for name in right_names]
        payload = {
            "received_monotonic": time.monotonic(),
            "joint_state_stamp_sec": float(message.header.stamp.sec)
            + float(message.header.stamp.nanosec) * 1e-9,
            "left_joint_position_rad": left,
            "right_joint_position_rad": right,
            "left_tcp_base_matrix": self.left_kinematics.forward(left).tolist(),
            "right_tcp_base_matrix": self.right_kinematics.forward(right).tolist(),
            "left_gripper_position": float(values.get("openarm_left_finger_joint1", 0.0)),
            "right_gripper_position": float(values.get("openarm_right_finger_joint1", 0.0)),
        }
        with self._lock:
            self._snapshot = payload
            self._last_receive = time.monotonic()

    def _serve(self) -> None:
        while not self._stop.is_set():
            try:
                client, _ = self._server.accept()
            except TimeoutError:
                continue
            except OSError:
                break
            with client:
                client.settimeout(2.0)
                reader = client.makefile("r", encoding="utf-8")
                writer = client.makefile("w", encoding="utf-8")
                try:
                    for request in reader:
                        if request.strip() != "GET":
                            response = {"ok": False, "error": "expected GET"}
                        else:
                            with self._lock:
                                snapshot = None if self._snapshot is None else dict(self._snapshot)
                                age = time.monotonic() - self._last_receive
                            response = {
                                "ok": snapshot is not None and age <= 0.25,
                                "age_sec": age,
                                "state": snapshot,
                            }
                            if not response["ok"]:
                                response["error"] = "joint state missing or stale"
                        writer.write(json.dumps(response, separators=(",", ":")) + "\n")
                        writer.flush()
                except (OSError, TimeoutError):
                    pass

    def close(self) -> None:
        self._stop.set()
        self._server.close()
        self._thread.join(timeout=1.0)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--urdf", type=Path, default=Path("/home/yjd/openarm_ws/generated/v10_bimanual.urdf"))
    parser.add_argument("--base-link", default="openarm_body_link0")
    parser.add_argument("--topic", default="/joint_states")
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()
    if not args.urdf.is_file():
        parser.error(f"URDF not found: {args.urdf}")
    rclpy.init()
    node = RosStateBridge(args)
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.close()
        node.destroy_node()
        rclpy.shutdown()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
