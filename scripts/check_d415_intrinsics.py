#!/usr/bin/env python3
from __future__ import annotations

import json
import sys
from pathlib import Path

import pyrealsense2 as rs
import yaml

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))

from scripts.estimate_block_pointcloud import RGBDCapture


def main() -> int:
    calibration = yaml.safe_load((REPO_ROOT / "config" / "calibration" /
                                  "chest_d415_eye_to_hand.yaml").read_text())
    expected = calibration["camera_intrinsics"]
    camera = RGBDCapture(640, 480, 30, serial=calibration["camera"]["camera_serial"])
    camera.start()
    try:
        actual = camera.profile.get_stream(rs.stream.color).as_video_stream_profile().get_intrinsics()
    finally:
        camera.stop()
    deltas = {name: float(getattr(actual, name) - expected[name])
              for name in ("fx", "fy", "ppx", "ppy")}
    result = {"serial": calibration["camera"]["camera_serial"],
              "actual": {name: getattr(actual, name)
                         for name in ("width", "height", "fx", "fy", "ppx", "ppy")},
              "calibration_delta": deltas}
    print(json.dumps(result))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
