#!/usr/bin/env python3
from __future__ import annotations

import argparse
from datetime import datetime
from pathlib import Path

import yaml


LIVE_STATE_FILES = {
    "right_arm": Path("/tmp/openarm_right_arm_live_state.yaml"),
    "left_arm": Path("/tmp/openarm_left_arm_live_state.yaml"),
}


def load_yaml(path: Path) -> dict:
    if not path.exists():
        return {"teaching_points": {"points": {}}}
    return yaml.safe_load(path.read_text(encoding="utf-8")) or {"teaching_points": {"points": {}}}


def joints_deg(joints_rad: dict[str, float]) -> dict[str, float]:
    return {
        name: round(float(value) * 180.0 / 3.141592653589793, 3)
        for name, value in joints_rad.items()
    }


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Record a teaching point from gravity_comp live-state YAML without opening CAN."
    )
    parser.add_argument("--name", required=True)
    parser.add_argument("--arm-side", choices=["right_arm", "left_arm"], required=True)
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("/home/yjd/openarm_skill_graph_demo/config/teaching_points.yaml"),
    )
    parser.add_argument("--state-file", type=Path, default=None)
    args = parser.parse_args()

    state_file = args.state_file or LIVE_STATE_FILES[args.arm_side]
    if not state_file.exists():
        raise FileNotFoundError(f"Live state file not found: {state_file}")
    state = yaml.safe_load(state_file.read_text(encoding="utf-8")) or {}
    joints_rad = state.get("joints_rad") or {}
    if len(joints_rad) != 7:
        raise ValueError(f"Expected 7 joints in {state_file}, got {len(joints_rad)}")

    payload = load_yaml(args.output)
    teaching = payload.setdefault("teaching_points", {})
    teaching["arm_side"] = args.arm_side
    teaching["recorded_at"] = datetime.now().isoformat(timespec="seconds")
    points = teaching.setdefault("points", {})
    points[args.name] = {
        "joints_rad": {name: float(value) for name, value in joints_rad.items()},
        "joints_deg": joints_deg(joints_rad),
        "gripper_rad": float(state.get("gripper_rad", 0.0)),
        "source": str(state_file),
        "source_recorded_at": state.get("recorded_at"),
        "recorded_at": datetime.now().isoformat(timespec="seconds"),
    }
    args.output.write_text(yaml.safe_dump(payload, allow_unicode=True, sort_keys=False), encoding="utf-8")
    print(f"Saved current {args.arm_side} live-state joints as '{args.name}' in {args.output}")
    print("source_recorded_at:", state.get("recorded_at"))
    print("joints_deg:", points[args.name]["joints_deg"])
    print("gripper_rad:", points[args.name]["gripper_rad"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
