#!/usr/bin/env python3
from __future__ import annotations

import argparse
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

import cv2
import numpy as np
import pyrealsense2 as rs
import yaml

REPO_ROOT = Path(__file__).resolve().parents[1]


def load_yaml(path: Path) -> dict:
    return yaml.safe_load(path.read_text(encoding="utf-8")) or {}


def matrix_from_payload(payload: dict) -> np.ndarray:
    return np.asarray(payload["matrix"], dtype=np.float64)


def transform_point(matrix: np.ndarray, point_xyz: np.ndarray) -> np.ndarray:
    point_h = np.ones(4, dtype=np.float64)
    point_h[:3] = point_xyz
    return (matrix @ point_h)[:3]


class PixelToBaseDebugger:
    def __init__(
        self,
        calibration_path: Path,
        config_path: Path,
        width: int,
        height: int,
        fps: int,
        serial: str | None = None,
    ):
        self.calibration_payload = load_yaml(calibration_path)
        self.config_payload = load_yaml(config_path)
        self.T_base_camera = matrix_from_payload(self.calibration_payload["calibration"]["T_base_camera"])
        self.camera_intrinsics = self._resolve_camera_intrinsics(calibration_path)
        self.workspace_plane_z_m = float(self.config_payload["eye_to_hand"]["workspace_plane_z_m"])
        self.workspace_plane_model = self.config_payload.get("eye_to_hand", {}).get("workspace_plane", {}) or {}
        self.pipeline = rs.pipeline()
        self.config = rs.config()
        if serial:
            self.config.enable_device(serial)
        self.config.enable_stream(rs.stream.color, width, height, rs.format.bgr8, fps)
        self.config.enable_stream(rs.stream.depth, width, height, rs.format.z16, fps)
        self.align = rs.align(rs.stream.color)
        self.depth_scale = 0.001
        self.latest_color: np.ndarray | None = None
        self.latest_depth: np.ndarray | None = None
        self.last_click: tuple[int, int] | None = None

    def _resolve_camera_intrinsics(self, calibration_path: Path) -> dict:
        intrinsics = self.calibration_payload.get("camera_intrinsics")
        if intrinsics:
            return intrinsics
        candidate_paths = [
            REPO_ROOT / "raw_data" / "calibration" / "eye_to_hand" / "session_006" / "metadata.yaml",
            REPO_ROOT / "raw_data" / "calibration" / "eye_to_hand" / "session_005" / "metadata.yaml",
            calibration_path,
        ]
        for candidate in candidate_paths:
            if not candidate.exists():
                continue
            payload = load_yaml(candidate)
            intrinsics = payload.get("camera_intrinsics")
            if intrinsics:
                return intrinsics
        raise KeyError(
            "camera_intrinsics not found in calibration output or fallback metadata files. "
            "Re-run solve_eye_to_hand_calibration.py after preserving metadata."
        )

    def start(self) -> None:
        profile = self.pipeline.start(self.config)
        self.depth_scale = float(profile.get_device().first_depth_sensor().get_depth_scale())
        self._wait_for_first_valid_frame()
        cv2.namedWindow("Pixel To Base Debugger")
        cv2.setMouseCallback("Pixel To Base Debugger", self.on_mouse)

    def stop(self) -> None:
        try:
            self.pipeline.stop()
        finally:
            cv2.destroyAllWindows()

    def _wait_for_first_valid_frame(self) -> None:
        last_error = None
        for _ in range(15):
            try:
                frames = self.pipeline.wait_for_frames(3000)
                aligned = self.align.process(frames)
                color_frame = aligned.get_color_frame()
                depth_frame = aligned.get_depth_frame()
                if color_frame and depth_frame:
                    self.latest_color = np.asanyarray(color_frame.get_data())
                    self.latest_depth = np.asanyarray(depth_frame.get_data())
                    return
                last_error = RuntimeError("Aligned D435 frame is missing color or depth stream")
            except RuntimeError as exc:
                last_error = exc
            time.sleep(0.2)
        raise RuntimeError(
            "D435 did not produce valid color+depth frames during startup. "
            "Likely causes: another process is using the camera, the stream has not fully started, "
            f"or the USB link is unstable. Last error: {last_error}"
        )

    def read(self) -> tuple[np.ndarray, np.ndarray]:
        last_error = None
        for _ in range(10):
            try:
                frames = self.pipeline.wait_for_frames(3000)
                break
            except RuntimeError as exc:
                last_error = exc
                time.sleep(0.1)
                continue
        else:
            raise RuntimeError(
                "Failed to receive D435 frames after retries. "
                "Check whether another program is occupying the camera "
                f"(e.g. realsense-viewer, another OpenCV script, RViz camera plugin). Last error: {last_error}"
            )
        aligned = self.align.process(frames)
        color_frame = aligned.get_color_frame()
        depth_frame = aligned.get_depth_frame()
        if not color_frame or not depth_frame:
            raise RuntimeError("Aligned D435 frame is missing color or depth stream")
        color = np.asanyarray(color_frame.get_data())
        depth = np.asanyarray(depth_frame.get_data())
        return color, depth

    def pixel_ray_in_camera(self, u: float, v: float) -> np.ndarray:
        fx = float(self.camera_intrinsics["fx"])
        fy = float(self.camera_intrinsics["fy"])
        ppx = float(self.camera_intrinsics["ppx"])
        ppy = float(self.camera_intrinsics["ppy"])
        ray = np.asarray([(u - ppx) / fx, (v - ppy) / fy, 1.0], dtype=np.float64)
        return ray / np.linalg.norm(ray)

    def pixel_to_plane_base(self, u: float, v: float) -> np.ndarray | None:
        origin = transform_point(self.T_base_camera, np.asarray([0.0, 0.0, 0.0], dtype=np.float64))
        ray_camera = self.pixel_ray_in_camera(u, v)
        ray_tip = transform_point(self.T_base_camera, ray_camera)
        ray_dir = ray_tip - origin
        if abs(ray_dir[2]) < 1e-9:
            return None
        scale = (self.workspace_plane_z_m - origin[2]) / ray_dir[2]
        if scale <= 0.0:
            return None
        return origin + scale * ray_dir

    def pixel_to_depth_base(self, u: int, v: int) -> tuple[float, np.ndarray] | None:
        if self.latest_depth is None:
            return None
        half = 1
        patch = self.latest_depth[max(0, v - half): v + half + 1, max(0, u - half): u + half + 1]
        valid = patch[patch > 0]
        if valid.size == 0:
            return None
        depth_m = float(np.median(valid) * self.depth_scale)
        fx = float(self.camera_intrinsics["fx"])
        fy = float(self.camera_intrinsics["fy"])
        ppx = float(self.camera_intrinsics["ppx"])
        ppy = float(self.camera_intrinsics["ppy"])
        point_camera = np.asarray(
            [
                (u - ppx) * depth_m / fx,
                (v - ppy) * depth_m / fy,
                depth_m,
            ],
            dtype=np.float64,
        )
        point_base = transform_point(self.T_base_camera, point_camera)
        return depth_m, point_base

    def on_mouse(self, event, x, y, _flags, _param) -> None:
        if event != cv2.EVENT_LBUTTONDOWN:
            return
        self.last_click = (int(x), int(y))
        plane_point = self.pixel_to_plane_base(x, y)
        depth_result = self.pixel_to_depth_base(int(x), int(y))
        print("", flush=True)
        print(f"pixel=({x}, {y})", flush=True)
        if self.workspace_plane_model.get("enabled", False):
            print(
                "workspace_plane_model="
                f" normal={self.workspace_plane_model.get('normal')}"
                f" offset_d={self.workspace_plane_model.get('offset_d')}",
                flush=True,
            )
        else:
            print(f"workspace_plane_z_m={self.workspace_plane_z_m:.3f}", flush=True)
        if plane_point is None:
            print("plane_base: unavailable", flush=True)
        else:
            print(
                "plane_base:"
                f" x={plane_point[0]:.4f} y={plane_point[1]:.4f} z={plane_point[2]:.4f}",
                flush=True,
            )
        if depth_result is None:
            print("depth_base: unavailable (invalid depth)", flush=True)
        else:
            depth_m, point_base = depth_result
            print(
                "depth_base:"
                f" depth_m={depth_m:.4f}"
                f" x={point_base[0]:.4f} y={point_base[1]:.4f} z={point_base[2]:.4f}",
                flush=True,
            )
        print("tip: plane_base 用于桌面投影；depth_base 更适合验证标定本身是否合理。", flush=True)

    def draw_overlay(self, frame: np.ndarray) -> np.ndarray:
        display = frame.copy()
        cv2.putText(
            display,
            (
                "Left click: print plane_base/depth_base | "
                + (
                    "plane=model"
                    if self.workspace_plane_model.get("enabled", False)
                    else f"plane_z={self.workspace_plane_z_m:.3f} m"
                )
                + " | q quit"
            ),
            (10, 24),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.55,
            (30, 255, 30),
            1,
            cv2.LINE_AA,
        )
        if self.last_click is not None:
            u, v = self.last_click
            cv2.drawMarker(display, (u, v), (0, 255, 255), cv2.MARKER_CROSS, 18, 2)
        return display

    def run(self) -> None:
        while True:
            color, depth = self.read()
            self.latest_color = color
            self.latest_depth = depth
            display = self.draw_overlay(color)
            cv2.imshow("Pixel To Base Debugger", display)
            key = cv2.waitKey(1) & 0xFF
            if key in (ord("q"), 27):
                return


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Debug pixel-to-base mapping using live RealSense frames.")
    parser.add_argument(
        "--calibration",
        default=str(REPO_ROOT / "config" / "eye_to_hand_calibration.yaml"),
    )
    parser.add_argument(
        "--config",
        default=str(REPO_ROOT / "config" / "calibration.yaml"),
    )
    parser.add_argument("--width", type=int, default=640)
    parser.add_argument("--height", type=int, default=480)
    parser.add_argument("--fps", type=int, default=30)
    parser.add_argument("--serial", default=None, help="Optional RealSense serial to avoid opening the wrong camera.")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    app = PixelToBaseDebugger(
        calibration_path=Path(args.calibration),
        config_path=Path(args.config),
        width=int(args.width),
        height=int(args.height),
        fps=int(args.fps),
        serial=args.serial,
    )
    app.start()
    try:
        app.run()
    finally:
        app.stop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
