#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np
import rclpy
import tf2_ros
import yaml
from scipy.spatial.transform import Rotation
from rclpy.node import Node


REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "src"))

from planning.grasp_center_alignment import compute_grasp_center_alignment


class TcpReader(Node):
    def __init__(self, base_frame: str, target_link: str) -> None:
        super().__init__("check_grasp_center_alignment")
        self.base_frame = base_frame
        self.target_link = target_link
        self.buffer = tf2_ros.Buffer()
        self.listener = tf2_ros.TransformListener(self.buffer, self)

    def read(self, timeout_sec: float = 3.0) -> np.ndarray:
        deadline = time.monotonic() + timeout_sec
        while rclpy.ok() and time.monotonic() < deadline:
            rclpy.spin_once(self, timeout_sec=0.05)
            try:
                transform = self.buffer.lookup_transform(
                    self.base_frame, self.target_link, rclpy.time.Time(),
                    timeout=rclpy.duration.Duration(seconds=0.1),
                ).transform
                pose = np.eye(4)
                pose[:3, :3] = Rotation.from_quat([
                    transform.rotation.x, transform.rotation.y,
                    transform.rotation.z, transform.rotation.w,
                ]).as_matrix()
                pose[:3, 3] = [
                    transform.translation.x, transform.translation.y, transform.translation.z,
                ]
                return pose
            except Exception:
                pass
        raise RuntimeError(f"Timed out reading TF {self.base_frame} -> {self.target_link}")


def valid_center(payload: dict) -> np.ndarray:
    valid = [item for item in payload.get("observations", []) if item.get("center_valid")]
    if len(valid) != 1:
        raise ValueError(f"expected exactly one valid cube center, got {len(valid)}")
    return np.asarray(valid[0]["center_base_xyz"], dtype=float)


def main() -> int:
    parser = argparse.ArgumentParser(description="Read-only contact-center alignment for world-Z descent")
    parser.add_argument("observation", type=Path)
    parser.add_argument("--base-frame", default="openarm_body_link0")
    parser.add_argument("--target-link", default="openarm_right_hand_tcp")
    parser.add_argument("--calibration", type=Path, default=REPO_ROOT / "config" / "calibration.yaml")
    parser.add_argument("--block-center-height", type=float, default=0.025)
    parser.add_argument("--grasp-config", type=Path, default=REPO_ROOT / "config" / "task_aware_grasp.yaml")
    args = parser.parse_args()
    grasp = yaml.safe_load(args.grasp_config.read_text(encoding="utf-8"))["task_aware_grasp"]
    if not grasp.get("grasp_center_verified") or grasp.get("tcp_to_grasp_center_m") is None:
        parser.error("physical grasp center is unverified; refusing an actionable alignment delta")

    observation = json.loads(args.observation.read_text(encoding="utf-8"))
    table = yaml.safe_load(args.calibration.read_text(encoding="utf-8"))["eye_to_hand"]["workspace_plane"]
    rclpy.init()
    node = TcpReader(args.base_frame, args.target_link)
    try:
        tcp = node.read()
    finally:
        node.destroy_node()
        rclpy.shutdown()
    result = compute_grasp_center_alignment(
        valid_center(observation), tcp,
        np.asarray(table["normal"], dtype=float), float(table["offset_d"]),
        block_center_height_m=args.block_center_height,
        tcp_to_grasp_center=np.asarray(grasp["tcp_to_grasp_center_m"], dtype=float),
        approach_direction_base=np.array([0.0, 0.0, -1.0]),
    )
    print(json.dumps({
        "block_center_base_xyz": result.block_center.tolist(),
        "contact_center_at_block_height_xyz": result.contact_center_at_block_height.tolist(),
        "planar_delta_m": result.planar_delta.tolist(),
        "planar_delta_mm": (result.planar_delta * 1000.0).tolist(),
        "within_2mm": bool(np.linalg.norm(result.planar_delta) <= 0.002),
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
