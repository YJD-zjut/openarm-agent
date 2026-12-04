#!/usr/bin/env python3
"""Record pivot-TCP samples from the gravity-compensation live-state file."""

from __future__ import annotations

import argparse
import json
import time
from datetime import datetime
from pathlib import Path

import yaml


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--arm-side", choices=["right_arm", "left_arm"], default="right_arm")
    parser.add_argument("--state-file", type=Path)
    parser.add_argument("--output", type=Path, default=Path("logs/pivot_tcp_samples_20260731.json"))
    args = parser.parse_args()

    state_file = args.state_file or Path(f"/tmp/openarm_{args.arm_side}_live_state.yaml")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    samples: list[dict] = []
    print(f"Reading: {state_file}")
    print("Keep the gripper center on the fixed cone tip.")
    print("n = record current pose, p = print current pose, q = save and quit")

    while True:
        command = input("[n/p/q] > ").strip().lower()
        if command not in {"n", "p", "q"}:
            print("Unknown command")
            continue
        if not state_file.exists():
            print(f"State file not found: {state_file}")
            continue
        state = yaml.safe_load(state_file.read_text(encoding="utf-8")) or {}
        joints = state.get("joints_rad") or {}
        if len(joints) != 7:
            print(f"Expected 7 joints, got {len(joints)}")
            continue
        if command in {"n", "p"}:
            print("joints_rad:", [round(float(joints[f"joint_{i}"]), 6) for i in range(1, 8)])
        if command == "n":
            samples.append(
                {
                    "index": len(samples),
                    "recorded_at": datetime.now().isoformat(timespec="seconds"),
                    "source_recorded_at": str(state.get("recorded_at", "")),
                    "joints_rad": {k: float(v) for k, v in joints.items()},
                    "gripper_rad": float(state.get("gripper_rad", 0.0)),
                }
            )
            print(f"Saved sample {len(samples)}/12")
        if command == "q":
            payload = {
                "stage": "pivot_tcp_calibration",
                "arm_side": args.arm_side,
                "state_file": str(state_file),
                "sample_count": len(samples),
                "samples": samples,
            }
            args.output.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
            print(f"Saved {len(samples)} samples to {args.output}")
            return 0
        time.sleep(0.05)


if __name__ == "__main__":
    raise SystemExit(main())
