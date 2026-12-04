#!/usr/bin/env python3
from __future__ import annotations

import argparse
from pathlib import Path

import cv2
import numpy as np
import pyrealsense2 as rs
import yaml
from ultralytics import YOLO


REPO_ROOT = Path(__file__).resolve().parents[1]
CLASS_NAMES = {
    0: "red_peg",
    1: "blue_side_hole",
}
CLASS_COLORS = {
    0: (0, 0, 255),
    1: (255, 180, 0),
}


def load_yaml(path: Path) -> dict:
    return yaml.safe_load(path.read_text(encoding="utf-8")) or {}


class RealSenseRGBD:
    def __init__(self, serial: str | None, width: int, height: int, fps: int) -> None:
        self.pipeline = rs.pipeline()
        self.config = rs.config()
        if serial:
            self.config.enable_device(str(serial))
        self.config.enable_stream(rs.stream.color, width, height, rs.format.bgr8, fps)
        self.config.enable_stream(rs.stream.depth, width, height, rs.format.z16, fps)
        self.align = rs.align(rs.stream.color)
        self.depth_scale = 0.001

    def __enter__(self) -> "RealSenseRGBD":
        profile = self.pipeline.start(self.config)
        sensor = profile.get_device().first_depth_sensor()
        self.depth_scale = float(sensor.get_depth_scale())
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        self.pipeline.stop()

    def read(self) -> tuple[np.ndarray, np.ndarray]:
        frames = self.pipeline.wait_for_frames()
        aligned = self.align.process(frames)
        color_frame = aligned.get_color_frame()
        depth_frame = aligned.get_depth_frame()
        if not color_frame or not depth_frame:
            raise RuntimeError("Failed to read aligned RGB-D frame")
        return np.asanyarray(color_frame.get_data()), np.asanyarray(depth_frame.get_data())


def median_depth(depth: np.ndarray, point: tuple[float, float], scale: float) -> float:
    x = int(round(point[0]))
    y = int(round(point[1]))
    if not (0 <= y < depth.shape[0] and 0 <= x < depth.shape[1]):
        return 0.0
    patch = depth[max(0, y - 2) : y + 3, max(0, x - 2) : x + 3].astype(np.float64)
    valid = patch[patch > 0]
    if valid.size == 0:
        return 0.0
    return float(np.median(valid) * scale)


def draw_prediction(
    image: np.ndarray,
    cls_id: int,
    conf: float,
    box: np.ndarray,
    keypoint: np.ndarray,
    depth_m: float,
) -> None:
    color = CLASS_COLORS.get(cls_id, (0, 255, 0))
    name = CLASS_NAMES.get(cls_id, str(cls_id))
    x1, y1, x2, y2 = [int(round(v)) for v in box]
    u, v = float(keypoint[0]), float(keypoint[1])
    cv2.rectangle(image, (x1, y1), (x2, y2), color, 2)
    cv2.drawMarker(image, (int(round(u)), int(round(v))), color, cv2.MARKER_CROSS, 28, 2)
    cv2.circle(image, (int(round(u)), int(round(v))), 5, color, 2)
    text = f"{name} conf={conf:.2f} px=({u:.1f},{v:.1f}) z={depth_m:.3f}m"
    cv2.putText(image, text, (max(8, x1), max(24, y1 - 8)), cv2.FONT_HERSHEY_SIMPLEX, 0.58, color, 2)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Live D415 connector YOLO-pose viewer.")
    parser.add_argument("--config", type=Path, default=REPO_ROOT / "config" / "connector_dataset.yaml")
    parser.add_argument(
        "--weights",
        type=Path,
        default=REPO_ROOT / "runs" / "connector_pose" / "connector_yolov8n_pose" / "weights" / "best.pt",
    )
    parser.add_argument("--serial", default=None)
    parser.add_argument("--width", type=int, default=None)
    parser.add_argument("--height", type=int, default=None)
    parser.add_argument("--fps", type=int, default=None)
    parser.add_argument("--conf", type=float, default=0.35)
    parser.add_argument("--window-name", default="Connector Pose Live")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    cfg = load_yaml(args.config).get("connector_dataset", {})
    camera_cfg = cfg.get("camera", {})
    serial = args.serial or camera_cfg.get("serial")
    width = int(args.width or camera_cfg.get("width", 640))
    height = int(args.height or camera_cfg.get("height", 480))
    fps = int(args.fps or camera_cfg.get("fps", 30))
    if not args.weights.exists():
        raise FileNotFoundError(f"weights not found: {args.weights}")

    model = YOLO(str(args.weights))
    with RealSenseRGBD(serial, width, height, fps) as camera:
        cv2.namedWindow(args.window_name, cv2.WINDOW_NORMAL)
        while True:
            color, depth = camera.read()
            display = color.copy()
            result = model.predict(source=color, conf=args.conf, verbose=False)[0]
            if result.boxes is not None and result.keypoints is not None and len(result.boxes) > 0:
                boxes = result.boxes.xyxy.cpu().numpy()
                classes = result.boxes.cls.cpu().numpy().astype(int)
                confs = result.boxes.conf.cpu().numpy()
                keypoints = result.keypoints.xy.cpu().numpy()
                for box, cls_id, conf, kpts in zip(boxes, classes, confs, keypoints):
                    kp = kpts[0]
                    depth_m = median_depth(depth, (float(kp[0]), float(kp[1])), camera.depth_scale)
                    draw_prediction(display, int(cls_id), float(conf), box, kp, depth_m)
            cv2.putText(
                display,
                "Connector Pose Live | q/Esc quit | no robot motion",
                (12, 28),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.68,
                (30, 220, 30),
                2,
            )
            cv2.imshow(args.window_name, display)
            key = cv2.waitKey(1) & 0xFF
            if key in (ord("q"), 27):
                break
        cv2.destroyWindow(args.window_name)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
