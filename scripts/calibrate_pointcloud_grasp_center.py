#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from datetime import datetime
from pathlib import Path

import yaml


REPO_ROOT = Path(__file__).resolve().parents[1]
ESTIMATE_SCRIPT = REPO_ROOT / "scripts" / "estimate_block_pointcloud.py"
DEFAULT_RAW_OUTPUT = Path("/tmp/openarm_block_pointcloud_calibration.json")
DEFAULT_CONFIG = REPO_ROOT / "config" / "pointcloud_grasp.yaml"


def run_estimator(args: argparse.Namespace) -> dict:
    output = Path(args.raw_output)
    cmd = [
        sys.executable,
        str(ESTIMATE_SCRIPT),
        "--block",
        args.block,
        "--num-frames",
        str(args.num_frames),
        "--samples",
        str(args.samples),
        "--sample-period",
        str(args.sample_period),
        "--output",
        str(output),
    ]
    subprocess.run(cmd, check=True, cwd=REPO_ROOT)
    return json.loads(output.read_text(encoding="utf-8"))


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Record the point-cloud center of a block placed at the known-good gripper "
            "pregrasp location."
        )
    )
    parser.add_argument("--block", default="red_block")
    parser.add_argument("--num-frames", type=int, default=8)
    parser.add_argument("--samples", type=int, default=7)
    parser.add_argument("--sample-period", type=float, default=0.25)
    parser.add_argument("--raw-output", type=Path, default=DEFAULT_RAW_OUTPUT)
    parser.add_argument("--config-output", type=Path, default=DEFAULT_CONFIG)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    payload = run_estimator(args)
    summary = payload.get("summary") or {}
    center = summary.get("center_median_xyz")
    std = summary.get("center_std_xyz")
    if center is None or len(center) != 3:
        print("Estimator output has no summary.center_median_xyz", file=sys.stderr)
        return 1

    config = {
        "pointcloud_grasp": {
            "block": args.block,
            "recorded_at": datetime.now().isoformat(timespec="seconds"),
            "center_base_xyz": [float(v) for v in center],
            "center_std_xyz": [float(v) for v in (std or [0.0, 0.0, 0.0])],
            "height_above_plane_m": float(summary.get("height_median_m", 0.0)),
            "tolerance_xyz_m": [0.010, 0.010, 0.020],
            "raw_output": str(Path(args.raw_output)),
        }
    }
    args.config_output.write_text(yaml.safe_dump(config, sort_keys=False), encoding="utf-8")
    print("pointcloud grasp center saved:", json.dumps(config, ensure_ascii=False))
    print(f"config: {args.config_output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
