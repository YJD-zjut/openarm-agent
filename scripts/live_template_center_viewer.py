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

import cv2
import numpy as np
import pyrealsense2 as rs
import yaml

REPO_ROOT = Path(__file__).resolve().parents[1]
SRC_ROOT = REPO_ROOT / "src"
if str(SRC_ROOT) not in sys.path:
    sys.path.insert(0, str(SRC_ROOT))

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


def draw_text(img, lines: list[tuple[str, tuple[int, int, int]]]) -> None:
    x, y0 = 12, 28
    for idx, (text, color) in enumerate(lines):
        y = y0 + idx * 26
        cv2.putText(img, text, (x + 1, y + 1), cv2.FONT_HERSHEY_SIMPLEX, 0.62, (0, 0, 0), 3)
        cv2.putText(img, text, (x, y), cv2.FONT_HERSHEY_SIMPLEX, 0.62, color, 2)


def draw_detection(
    frame: np.ndarray,
    detection: dict,
    center_x: float,
    center_y: float,
    tol_x: float,
    tol_y: float,
) -> np.ndarray:
    output = frame.copy()
    green = (40, 220, 40)
    red = (40, 40, 230)
    yellow = (40, 220, 220)
    white = (230, 230, 230)
    if detection.get("visible", False):
        x, y, w, h = detection["bbox"]
        x1, y1 = int(round(x)), int(round(y))
        x2, y2 = int(round(x + w)), int(round(y + h))
        cv2.rectangle(output, (x1, y1), (x2, y2), green, 2)
        u, v = detection["pixel_center"]
        cv2.circle(output, (int(round(u)), int(round(v))), 5, green, -1)
        world_xy = detection.get("world_xy")
        if world_xy is not None:
            wx, wy = float(world_xy[0]), float(world_xy[1])
            dx = wx - center_x
            dy = wy - center_y
            in_x = abs(dx) <= tol_x
            in_y = abs(dy) <= tol_y
            inside = in_x and in_y
            lines = [
                (f"world_xy: x={wx:+.4f}  y={wy:+.4f}", white),
                (f"target  : x={center_x:+.4f}  y={center_y:+.4f}", white),
                (f"delta   : dx={dx*100:+.1f}cm  dy={dy*100:+.1f}cm", green if inside else yellow),
                (f"window  : tol_x={tol_x*100:.1f}cm tol_y={tol_y*100:.1f}cm  {'OK' if inside else 'MOVE BLOCK'}", green if inside else red),
                ("adjust  : make dx,dy close to 0; q quit; p print", white),
            ]
        else:
            lines = [("detected but no world_xy", red)]
    else:
        lines = [("red_block not detected", red), ("move block into camera view; q quit", white)]
    draw_text(output, lines)
    return output


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Live YOLO/template-center viewer for manual block placement.")
    parser.add_argument("--block", default="red_block")
    parser.add_argument("--center-x", type=float, default=0.37858)
    parser.add_argument("--center-y", type=float, default=-0.14220)
    parser.add_argument("--tol-x", type=float, default=0.01)
    parser.add_argument("--tol-y", type=float, default=0.01)
    parser.add_argument("--width", type=int, default=640)
    parser.add_argument("--height", type=int, default=480)
    parser.add_argument("--fps", type=int, default=30)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    detector = build_detector()
    capture = RealSenseColorCapture(width=args.width, height=args.height, fps=args.fps)
    capture.start()
    window_name = "OpenArm Template Center Viewer"
    try:
        while True:
            frame = capture.read()
            detection = detector.detect_blocks([args.block], image=frame)[args.block]
            display = draw_detection(frame, detection, args.center_x, args.center_y, args.tol_x, args.tol_y)
            cv2.imshow(window_name, display)
            key = cv2.waitKey(1) & 0xFF
            if key == ord("q") or key == 27:
                break
            if key == ord("p"):
                print(json.dumps(detection, ensure_ascii=False))
    finally:
        capture.stop()
        cv2.destroyAllWindows()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
