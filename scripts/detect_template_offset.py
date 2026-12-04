#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path


def sanitize_pythonpath() -> None:
    current = os.environ.get("PYTHONPATH", "")
    if current:
        filtered = [entry for entry in current.split(":") if entry and ".pydeps" not in entry]
        os.environ["PYTHONPATH"] = ":".join(filtered)
    sys.path[:] = [entry for entry in sys.path if ".pydeps" not in entry]


sanitize_pythonpath()

import numpy as np
import pyrealsense2 as rs
import yaml

REPO_ROOT = Path(__file__).resolve().parents[1]
SRC_ROOT = REPO_ROOT / "src"
if str(SRC_ROOT) not in sys.path:
    sys.path.insert(0, str(SRC_ROOT))

from logger import setup_logger
from perception.planar_calibration import PlanarCalibration
from perception.yolo_detector import YOLODetector


class RealSenseColorCapture:
    def __init__(self, width: int = 640, height: int = 480, fps: int = 30):
        self.pipeline = rs.pipeline()
        self.config = rs.config()
        self.config.enable_stream(rs.stream.color, width, height, rs.format.bgr8, fps)
        self.started = False

    def start(self) -> None:
        self.pipeline.start(self.config)
        self.started = True

    def read(self) -> np.ndarray:
        frames = self.pipeline.wait_for_frames()
        color_frame = frames.get_color_frame()
        if not color_frame:
            raise RuntimeError("Failed to read color frame from RealSense")
        return np.asanyarray(color_frame.get_data())

    def stop(self) -> None:
        if self.started:
            self.pipeline.stop()
            self.started = False


def load_yaml(name: str) -> dict:
    return yaml.safe_load((REPO_ROOT / "config" / name).read_text(encoding="utf-8"))


def detect_best(block: str, num_frames: int, width: int, height: int, fps: int) -> dict:
    assembly_cfg = load_yaml("assembly_objects.yaml")
    perception_cfg = load_yaml("perception_config.yaml")
    detector_cfg = dict(perception_cfg["perception"])
    detector_cfg["repo_root"] = str(REPO_ROOT)
    calibration = PlanarCalibration(REPO_ROOT / detector_cfg["calibration"]["calibration_file"])
    detector = YOLODetector(assembly_cfg, detector_cfg, calibration)
    capture = RealSenseColorCapture(width=width, height=height, fps=fps)
    best = None
    capture.start()
    try:
        for _ in range(max(1, num_frames)):
            frame = capture.read()
            detection = detector.detect_blocks([block], image=frame)[block]
            if detection.get("visible", False) and (
                best is None or float(detection.get("confidence", 0.0)) > float(best.get("confidence", 0.0))
            ):
                best = detection
    finally:
        capture.stop()
    if best is None:
        return {"name": block, "visible": False}
    return best


def clamp(value: float, limit: float) -> float:
    return max(-limit, min(limit, value))


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Detect block at clearance_high and compute template XY offset.")
    parser.add_argument("--block", default="red_block")
    parser.add_argument("--num-frames", type=int, default=20)
    parser.add_argument("--width", type=int, default=640)
    parser.add_argument("--height", type=int, default=480)
    parser.add_argument("--fps", type=int, default=30)
    parser.add_argument("--template-center-x", type=float, default=0.37858)
    parser.add_argument("--template-center-y", type=float, default=-0.14220)
    parser.add_argument("--max-dx", type=float, default=0.025)
    parser.add_argument("--max-dy", type=float, default=0.025)
    parser.add_argument("--deadband", type=float, default=0.005)
    parser.add_argument("--output", type=Path, default=Path("/tmp/openarm_visual_template_offset.json"))
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    logger = setup_logger()
    detection = detect_best(args.block, args.num_frames, args.width, args.height, args.fps)
    logger.info("Detection: %s", json.dumps(detection, ensure_ascii=False))
    if not detection.get("visible", False):
        print(f"{args.block} not detected. Abort.")
        return 1
    world_xy = detection.get("world_xy")
    if world_xy is None:
        print(f"{args.block} detected but has no world_xy. Abort.")
        return 1

    block_x, block_y = float(world_xy[0]), float(world_xy[1])
    raw_dx = block_x - float(args.template_center_x)
    raw_dy = block_y - float(args.template_center_y)
    if abs(raw_dx) < args.deadband:
        raw_dx = 0.0
    if abs(raw_dy) < args.deadband:
        raw_dy = 0.0
    dx = clamp(raw_dx, args.max_dx)
    dy = clamp(raw_dy, args.max_dy)
    payload = {
        "block": args.block,
        "block_world_xy": [block_x, block_y],
        "template_center_xy": [float(args.template_center_x), float(args.template_center_y)],
        "raw_delta_xy": [raw_dx, raw_dy],
        "applied_delta_xy": [dx, dy],
        "clamped": [abs(raw_dx) > args.max_dx, abs(raw_dy) > args.max_dy],
        "confidence": float(detection.get("confidence", 0.0)),
    }
    args.output.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print("template offset:", json.dumps(payload, ensure_ascii=False))
    print(f"saved: {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
