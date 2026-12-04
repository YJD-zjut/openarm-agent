#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np

from perception.foundationpose_adapter import load_T_base_camera
from perception.pose_disambiguation import resolve_horizontal_peg_direction


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--pose-json", type=Path, required=True)
    parser.add_argument("--calibration", type=Path, required=True)
    parser.add_argument("--target-pose-json", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()

    payload = json.loads(args.pose_json.read_text(encoding="utf-8"))
    target = json.loads(args.target_pose_json.read_text(encoding="utf-8"))
    T_base_camera = load_T_base_camera(args.calibration)
    T_camera = np.asarray(payload["T_camera_block"], dtype=np.float64)
    T_target = T_base_camera @ np.asarray(target["T_camera_block"], dtype=np.float64)
    T_base = T_base_camera @ T_camera
    corrected = resolve_horizontal_peg_direction(T_base, T_target[:3, 3])
    payload["T_camera_block"] = (np.linalg.inv(T_base_camera) @ corrected).tolist()
    payload["pose_disambiguation"] = {
        "method": "horizontal_peg_toward_target_yaw_pi_candidate",
        "target_pose_json": str(args.target_pose_json),
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"output": str(args.output), "T_base_block": corrected.tolist()}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
