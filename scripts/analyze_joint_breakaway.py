#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import yaml


REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))

from src.controllers.joint_response_identification import (  # noqa: E402
    analyze_breakaway_trials,
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Combine joint breakaway logs into a disabled response model."
    )
    parser.add_argument("logs", type=Path, nargs="+")
    parser.add_argument(
        "--output",
        type=Path,
        default=REPO_ROOT / "config" / "joint_response_compensation.yaml",
    )
    parser.add_argument("--detection-threshold-rad", type=float, default=0.0003)
    parser.add_argument("--jump-threshold-rad", type=float, default=0.002)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    payloads = [
        (path, json.loads(path.read_text(encoding="utf-8"))) for path in args.logs
    ]
    analysis = analyze_breakaway_trials(
        payloads,
        detection_threshold_rad=args.detection_threshold_rad,
        jump_threshold_rad=args.jump_threshold_rad,
    )
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        yaml.safe_dump(
            {"joint_response_compensation": analysis},
            sort_keys=False,
        ),
        encoding="utf-8",
    )
    print(
        f"saved={args.output} "
        f"usable={analysis['model_usable_for_cartesian_servo']}",
        flush=True,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
