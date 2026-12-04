#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import os
import sys
import time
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


def build_detector():
    assembly_cfg = load_yaml("assembly_objects.yaml")
    perception_cfg = load_yaml("perception_config.yaml")
    detector_cfg = dict(perception_cfg["perception"])
    detector_cfg["repo_root"] = str(REPO_ROOT)
    calibration = PlanarCalibration(REPO_ROOT / detector_cfg["calibration"]["calibration_file"])
    return YOLODetector(assembly_cfg, detector_cfg, calibration)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Calibrate visual template center by repeated YOLO world_xy samples.")
    parser.add_argument("--block", default="red_block")
    parser.add_argument("--samples", type=int, default=7)
    parser.add_argument("--frames-per-sample", type=int, default=10)
    parser.add_argument("--sample-period", type=float, default=0.25)
    parser.add_argument("--width", type=int, default=640)
    parser.add_argument("--height", type=int, default=480)
    parser.add_argument("--fps", type=int, default=30)
    parser.add_argument("--output", type=Path, default=Path("/tmp/openarm_template_center.json"))
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    logger = setup_logger()
    detector = build_detector()
    capture = RealSenseColorCapture(width=args.width, height=args.height, fps=args.fps)
    samples: list[dict] = []
    capture.start()
    try:
        for sample_idx in range(max(1, args.samples)):
            best = None
            for _ in range(max(1, args.frames_per_sample)):
                frame = capture.read()
                detection = detector.detect_blocks([args.block], image=frame)[args.block]
                if detection.get("visible", False) and detection.get("world_xy") is not None and (
                    best is None or float(detection.get("confidence", 0.0)) > float(best.get("confidence", 0.0))
                ):
                    best = detection
            if best is None:
                logger.warning("sample %d: no visible detection", sample_idx + 1)
            else:
                xy = [float(best["world_xy"][0]), float(best["world_xy"][1])]
                sample = {
                    "sample": sample_idx + 1,
                    "world_xy": xy,
                    "confidence": float(best.get("confidence", 0.0)),
                    "pixel_center": best.get("pixel_center"),
                    "bbox": best.get("bbox"),
                }
                samples.append(sample)
                logger.info("sample %d: %s", sample_idx + 1, json.dumps(sample, ensure_ascii=False))
            time.sleep(max(0.0, args.sample_period))
    finally:
        capture.stop()

    if not samples:
        print("No valid samples. Abort.")
        return 1

    arr = np.asarray([s["world_xy"] for s in samples], dtype=np.float64)
    median = np.median(arr, axis=0)
    mean = np.mean(arr, axis=0)
    std = np.std(arr, axis=0)
    min_xy = np.min(arr, axis=0)
    max_xy = np.max(arr, axis=0)
    payload = {
        "block": args.block,
        "num_valid": len(samples),
        "center_median_xy": median.tolist(),
        "center_mean_xy": mean.tolist(),
        "std_xy": std.tolist(),
        "range_xy": [min_xy.tolist(), max_xy.tolist()],
        "samples": samples,
    }
    args.output.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print("template center calibration:", json.dumps(payload, ensure_ascii=False))
    print(f"saved: {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
