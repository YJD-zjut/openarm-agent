#!/usr/bin/env python3
from __future__ import annotations

import argparse
from datetime import datetime
from pathlib import Path

import rclpy
import yaml

from read_current_joint_state import JointStateReader


def load_yaml(path: Path) -> dict:
    if not path.exists():
        return {"teaching_points": {"points": {}}}
    return yaml.safe_load(path.read_text(encoding="utf-8")) or {"teaching_points": {"points": {}}}


def main() -> int:
    parser = argparse.ArgumentParser(description="Record current ROS /joint_states as a teaching point.")
    parser.add_argument("--name", required=True, help="Point name, e.g. pregrasp, grasp, lift.")
    parser.add_argument("--arm-side", choices=["left", "right"], default="right")
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("/home/yjd/openarm_skill_graph_demo/config/teaching_points.yaml"),
    )
    parser.add_argument("--timeout-sec", type=float, default=3.0)
    args = parser.parse_args()

    rclpy.init()
    node = JointStateReader(args.arm_side)
    try:
        joints = node.read(args.timeout_sec)
    finally:
        node.destroy_node()
        rclpy.shutdown()

    payload = load_yaml(args.output)
    teaching = payload.setdefault("teaching_points", {})
    teaching["arm_side"] = f"{args.arm_side}_arm"
    teaching.setdefault("points", {})
    teaching["recorded_at"] = datetime.now().isoformat(timespec="seconds")
    teaching["points"][args.name] = {
        "joints_rad": {f"joint_{idx}": float(value) for idx, value in enumerate(joints, start=1)},
        "joints_deg": {f"joint_{idx}": round(float(value) * 180.0 / 3.141592653589793, 3) for idx, value in enumerate(joints, start=1)},
        "gripper_rad": None,
        "recorded_at": datetime.now().isoformat(timespec="seconds"),
    }

    args.output.write_text(yaml.safe_dump(payload, allow_unicode=True, sort_keys=False), encoding="utf-8")
    print(f"Saved current {args.arm_side} joints as '{args.name}' in {args.output}")
    print("joints_deg:", teaching["points"][args.name]["joints_deg"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
