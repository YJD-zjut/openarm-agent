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
        filtered = [
            entry
            for entry in current.split(":")
            if entry and ".pydeps" not in entry and "/usr/local/lib/python3.10/dist-packages" not in entry
        ]
        os.environ["PYTHONPATH"] = ":".join(filtered)
    sys.path[:] = [
        entry
        for entry in sys.path
        if ".pydeps" not in entry and "/usr/local/lib/python3.10/dist-packages" not in entry
    ]


def prioritize_system_cv2() -> None:
    user_site = "/home/yjd/.local/lib/python3.10/site-packages"
    if user_site in sys.path:
        sys.path.remove(user_site)
        sys.path.append(user_site)


sanitize_pythonpath()
prioritize_system_cv2()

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


def load_yaml(name: str) -> dict:
    return yaml.safe_load((REPO_ROOT / "config" / name).read_text(encoding="utf-8"))


class RealSenseColorCapture:
    def __init__(self, width: int = 640, height: int = 480, fps: int = 30, serial: str | None = None):
        self.pipeline = rs.pipeline()
        self.config = rs.config()
        if serial:
            self.config.enable_device(serial)
        self.config.enable_stream(rs.stream.color, width, height, rs.format.bgr8, fps)
        self.started = False

    def start(self) -> None:
        self.pipeline.start(self.config)
        self.started = True

    def read(self) -> np.ndarray:
        frames = self.pipeline.wait_for_frames()
        color_frame = frames.get_color_frame()
        if not color_frame:
            raise RuntimeError("Failed to read color frame from D435")
        return np.asanyarray(color_frame.get_data())

    def stop(self) -> None:
        if self.started:
            self.pipeline.stop()
            self.started = False


class OpenCVCapture:
    def __init__(self, camera_index: int):
        self.camera_index = camera_index
        self.cap = cv2.VideoCapture(camera_index)
        if not self.cap.isOpened():
            raise RuntimeError(f"Failed to open camera index {camera_index}")

    def start(self) -> None:
        return

    def read(self) -> np.ndarray:
        ok, frame = self.cap.read()
        if not ok or frame is None:
            raise RuntimeError(f"Failed to read frame from camera index {self.camera_index}")
        return frame

    def stop(self) -> None:
        self.cap.release()


def draw_detections(frame: np.ndarray, detections: dict[str, dict]) -> np.ndarray:
    output = frame.copy()
    colors = {
        "red_block": (40, 40, 220),
        "blue_block": (220, 120, 40),
        "green_block": (40, 180, 40),
        "yellow_block": (20, 220, 220),
    }
    for object_name, class_detections in detections.items():
        if isinstance(class_detections, dict):
            class_detections = [class_detections]
        for index, det in enumerate(class_detections):
            if not det.get("visible", False):
                continue
            x, y, w, h = det["bbox"]
            x1, y1, x2, y2 = int(round(x)), int(round(y)), int(round(x + w)), int(round(y + h))
            color = colors.get(object_name, (200, 200, 200))
            cv2.rectangle(output, (x1, y1), (x2, y2), color, 2)
            label = f"{object_name}#{index + 1} {det['confidence']:.2f}"
            world_xy = det.get("world_xy")
            if world_xy is not None:
                label += f" ({world_xy[0]:.3f}, {world_xy[1]:.3f})"
            cv2.putText(output, label, (x1, max(20, y1 - 8)), cv2.FONT_HERSHEY_SIMPLEX, 0.55, color, 2)
            u, v = det["pixel_center"]
            cv2.circle(output, (int(round(u)), int(round(v))), 3, color, -1)

    cv2.putText(
        output,
        "Keys: q=quit  p=print detections",
        (16, 28),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.7,
        (40, 220, 40),
        2,
    )
    return output


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--camera", default="0")
    parser.add_argument("--serial", default=None, help="Optional RealSense serial, e.g. chest D415 035622061159.")
    parser.add_argument("--weights", default=None, help="Optional YOLO weights path relative to the repository or absolute.")
    parser.add_argument("--required", nargs="*", default=["red_block"])
    parser.add_argument("--width", type=int, default=640)
    parser.add_argument("--height", type=int, default=480)
    parser.add_argument("--fps", type=int, default=30)
    args = parser.parse_args()

    assembly_cfg = load_yaml("assembly_objects.yaml")
    perception_cfg = load_yaml("perception_config.yaml")
    detector_cfg = dict(perception_cfg["perception"])
    detector_cfg.setdefault("yolo", {})
    if args.weights:
        detector_cfg["yolo"]["weights"] = args.weights
    detector_cfg["yolo"]["allow_mock_if_missing"] = False
    detector_cfg["repo_root"] = str(REPO_ROOT)
    calibration = PlanarCalibration(REPO_ROOT / detector_cfg["calibration"]["calibration_file"])
    detector = YOLODetector(assembly_cfg, detector_cfg, calibration)

    capture = None
    capture_mode = "realsense"
    try:
        capture = RealSenseColorCapture(width=args.width, height=args.height, fps=args.fps, serial=args.serial)
        capture.start()
    except Exception:
        camera_index = int(args.camera)
        capture = OpenCVCapture(camera_index)
        capture.start()
        capture_mode = f"opencv:{camera_index}"
        print(f"Falling back to OpenCV camera capture: {capture_mode}")
    last_detections: dict[str, dict] = {}

    try:
        while True:
            frame = capture.read()
            last_detections = detector.detect_instances(args.required, image=frame)
            display = draw_detections(frame, last_detections)
            cv2.imshow("YOLO Detector", display)
            key = cv2.waitKey(1) & 0xFF
            if key == ord("q"):
                break
            if key == ord("p"):
                print(
                    json.dumps(
                        {
                            "camera": args.camera,
                            "capture_mode": capture_mode,
                            "detector": detector.detector_name,
                            "detections": last_detections,
                        },
                        ensure_ascii=False,
                        indent=2,
                    )
                )
    finally:
        capture.stop()
        cv2.destroyAllWindows()

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
