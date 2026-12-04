#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import yaml

REPO_ROOT = Path(__file__).resolve().parents[1]
SRC_ROOT = REPO_ROOT / "src"
if str(SRC_ROOT) not in sys.path:
    sys.path.insert(0, str(SRC_ROOT))

from perception.color_detector import ColorDetector
from perception.planar_calibration import PlanarCalibration


def load_yaml(name: str) -> dict:
    return yaml.safe_load((REPO_ROOT / "config" / name).read_text(encoding="utf-8"))


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--objects", nargs="+", default=["red_block", "blue_block"])
    args = parser.parse_args()

    detector = ColorDetector(load_yaml("assembly_objects.yaml"), PlanarCalibration(REPO_ROOT / "config" / "calibration.yaml"))
    detections = detector.detect_blocks(args.objects)
    print(json.dumps(detections, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
