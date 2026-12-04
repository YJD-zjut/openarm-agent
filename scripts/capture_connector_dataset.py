#!/usr/bin/env python3
from __future__ import annotations

import argparse
from datetime import datetime
import json
import sys
from pathlib import Path

import cv2
import numpy as np
import pyrealsense2 as rs
import yaml


REPO_ROOT = Path(__file__).resolve().parents[1]


def load_yaml(path: Path) -> dict:
    return yaml.safe_load(path.read_text(encoding="utf-8")) or {}


def now_id() -> str:
    return datetime.now().strftime("%Y%m%d_%H%M%S_%f")


class RealSenseRGBD:
    def __init__(self, serial: str | None, width: int, height: int, fps: int) -> None:
        self.pipeline = rs.pipeline()
        self.config = rs.config()
        if serial:
            self.config.enable_device(str(serial))
        self.config.enable_stream(rs.stream.color, width, height, rs.format.bgr8, fps)
        self.config.enable_stream(rs.stream.depth, width, height, rs.format.z16, fps)
        self.align = rs.align(rs.stream.color)
        self.profile = None
        self.depth_scale = 0.001

    def __enter__(self) -> "RealSenseRGBD":
        self.profile = self.pipeline.start(self.config)
        sensor = self.profile.get_device().first_depth_sensor()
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

    def intrinsics_dict(self) -> dict:
        if self.profile is None:
            return {}
        stream = self.profile.get_stream(rs.stream.color).as_video_stream_profile()
        intr = stream.get_intrinsics()
        return {
            "width": int(intr.width),
            "height": int(intr.height),
            "fx": float(intr.fx),
            "fy": float(intr.fy),
            "ppx": float(intr.ppx),
            "ppy": float(intr.ppy),
            "model": str(intr.model),
            "coeffs": [float(v) for v in intr.coeffs],
        }


class CaptureApp:
    def __init__(self, args: argparse.Namespace, cfg: dict) -> None:
        self.args = args
        self.cfg = cfg
        self.labels = list(cfg.get("labels", ["red_peg", "blue_hole"]))
        self.label_index = 0
        if args.label:
            if args.label not in self.labels:
                self.labels.append(args.label)
            self.label_index = self.labels.index(args.label)
        self.point: tuple[int, int] | None = None
        self.last_color: np.ndarray | None = None
        self.last_depth: np.ndarray | None = None
        self.depth_scale = 0.001
        self.intrinsics: dict = {}
        self.out_root = Path(args.output_root or cfg.get("output", {}).get("root", "datasets/connector_keypoints"))
        if not self.out_root.is_absolute():
            self.out_root = REPO_ROOT / self.out_root
        self.window_name = str(cfg.get("display", {}).get("window_name", "Connector Dataset Capture"))

    @property
    def label(self) -> str:
        return self.labels[self.label_index]

    def set_label(self, index: int) -> None:
        if 0 <= index < len(self.labels):
            self.label_index = index
            self.point = None

    def on_mouse(self, event, x, y, flags, param) -> None:
        if event == cv2.EVENT_LBUTTONDOWN:
            self.point = (int(x), int(y))

    def draw(self, color: np.ndarray) -> np.ndarray:
        image = color.copy()
        h, w = image.shape[:2]
        if self.point is not None:
            cv2.drawMarker(image, self.point, (0, 255, 255), cv2.MARKER_CROSS, 22, 2)
            cv2.circle(image, self.point, 5, (0, 255, 255), 2)
            depth_m = self.depth_at_point(self.point)
            cv2.putText(
                image,
                f"point={self.point} depth={depth_m:.4f}m",
                (12, h - 18),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.6,
                (0, 255, 255),
                2,
            )
        if self.cfg.get("display", {}).get("draw_crosshair", True):
            cv2.line(image, (w // 2 - 12, h // 2), (w // 2 + 12, h // 2), (80, 180, 80), 1)
            cv2.line(image, (w // 2, h // 2 - 12), (w // 2, h // 2 + 12), (80, 180, 80), 1)
        if self.cfg.get("display", {}).get("draw_help", True):
            lines = [
                "Connector Dataset Capture",
                f"label: {self.label} | samples: {self.sample_count()}",
                "1 red_peg | 2 blue_side_hole | click center | s save | c clear | q quit",
            ]
            for idx, text in enumerate(lines):
                cv2.putText(
                    image,
                    text,
                    (12, 26 + idx * 26),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.65,
                    (30, 220, 30),
                    2,
                )
        return image

    def sample_count(self) -> int:
        label_dir = self.out_root / self.label
        return len(list(label_dir.glob("*.json"))) if label_dir.exists() else 0

    def depth_at_point(self, point: tuple[int, int]) -> float:
        if self.last_depth is None:
            return 0.0
        x, y = point
        if not (0 <= y < self.last_depth.shape[0] and 0 <= x < self.last_depth.shape[1]):
            return 0.0
        patch = self.last_depth[max(0, y - 2) : y + 3, max(0, x - 2) : x + 3].astype(np.float64)
        valid = patch[patch > 0]
        if valid.size == 0:
            return 0.0
        return float(np.median(valid) * self.depth_scale)

    def save(self) -> Path:
        if self.last_color is None or self.last_depth is None:
            raise RuntimeError("No frame available")
        if self.point is None:
            raise RuntimeError("Click connector center before saving")
        sample_id = now_id()
        label_dir = self.out_root / self.label
        label_dir.mkdir(parents=True, exist_ok=True)
        rgb_path = label_dir / f"{sample_id}_rgb.png"
        depth_path = label_dir / f"{sample_id}_depth.npy"
        depth_png_path = label_dir / f"{sample_id}_depth_mm.png"
        json_path = label_dir / f"{sample_id}.json"
        cv2.imwrite(str(rgb_path), self.last_color)
        np.save(depth_path, self.last_depth)
        cv2.imwrite(str(depth_png_path), self.last_depth)
        payload = {
            "sample_id": sample_id,
            "label": self.label,
            "rgb_path": str(rgb_path),
            "depth_npy_path": str(depth_path),
            "depth_png_path": str(depth_png_path),
            "connector_center_px": [int(self.point[0]), int(self.point[1])],
            "connector_depth_m": self.depth_at_point(self.point),
            "depth_scale": self.depth_scale,
            "intrinsics": self.intrinsics,
            "camera_serial": self.args.serial,
            "created_at": datetime.now().isoformat(timespec="milliseconds"),
        }
        json_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        return json_path

    def run(self) -> int:
        camera_cfg = self.cfg.get("camera", {})
        serial = self.args.serial or camera_cfg.get("serial")
        width = int(self.args.width or camera_cfg.get("width", 640))
        height = int(self.args.height or camera_cfg.get("height", 480))
        fps = int(self.args.fps or camera_cfg.get("fps", 30))
        with RealSenseRGBD(serial, width, height, fps) as camera:
            self.depth_scale = camera.depth_scale
            self.intrinsics = camera.intrinsics_dict()
            cv2.namedWindow(self.window_name, cv2.WINDOW_NORMAL)
            cv2.setMouseCallback(self.window_name, self.on_mouse)
            while True:
                self.last_color, self.last_depth = camera.read()
                cv2.imshow(self.window_name, self.draw(self.last_color))
                key = cv2.waitKey(1) & 0xFF
                if key in (ord("q"), 27):
                    break
                if key == ord("1"):
                    self.set_label(0)
                elif key == ord("2"):
                    self.set_label(1)
                elif key == ord("c"):
                    self.point = None
                elif key == ord("s"):
                    try:
                        path = self.save()
                        print(f"saved: {path}", flush=True)
                    except Exception as exc:
                        print(f"save failed: {exc}", flush=True)
            cv2.destroyWindow(self.window_name)
        return 0


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Capture local connector keypoint RGB-D samples.")
    parser.add_argument("--config", type=Path, default=REPO_ROOT / "config" / "connector_dataset.yaml")
    parser.add_argument("--serial", default=None)
    parser.add_argument("--width", type=int, default=None)
    parser.add_argument("--height", type=int, default=None)
    parser.add_argument("--fps", type=int, default=None)
    parser.add_argument("--label", choices=["red_peg", "blue_side_hole"], default=None)
    parser.add_argument("--output-root", default=None)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    cfg = load_yaml(args.config)["connector_dataset"]
    return CaptureApp(args, cfg).run()


if __name__ == "__main__":
    raise SystemExit(main())
