#!/usr/bin/env python3
from __future__ import annotations

import argparse
import os
import sys
import time


def sanitize_python_path() -> None:
    blocked_markers = (
        "/home/yjd/openarm_ws/.pydeps",
        "/usr/local/lib/python3.10/dist-packages",
    )
    sys.path[:] = [
        entry for entry in sys.path if not any(marker in (entry or "") for marker in blocked_markers)
    ]
    pythonpath = os.environ.get("PYTHONPATH", "")
    if pythonpath:
        filtered = [
            entry
            for entry in pythonpath.split(":")
            if entry and not any(marker in entry for marker in blocked_markers)
        ]
        os.environ["PYTHONPATH"] = ":".join(filtered)


def prioritize_system_cv2() -> None:
    user_site = "/home/yjd/.local/lib/python3.10/site-packages"
    if user_site in sys.path:
        sys.path.remove(user_site)


sanitize_python_path()
prioritize_system_cv2()

import cv2
# pyrealsense2 is installed in the user site, while the user OpenCV build has
# no GTK support. Load system cv2 first, then expose the RealSense binding.
sys.path.insert(0, "/home/yjd/.local/lib/python3.10/site-packages")
import numpy as np
import pyrealsense2 as rs


class Camera:
    def __init__(self, label: str, serial: str, width: int, height: int, fps: int):
        self.label = label
        self.serial = serial
        self.pipeline = rs.pipeline()
        self.config = rs.config()
        self.config.enable_device(serial)
        self.config.enable_stream(rs.stream.color, width, height, rs.format.bgr8, fps)

    def start(self) -> None:
        self.pipeline.start(self.config)
        for _ in range(10):
            self.pipeline.wait_for_frames(2000)

    def read(self) -> np.ndarray:
        frames = self.pipeline.wait_for_frames(2000)
        color_frame = frames.get_color_frame()
        if not color_frame:
            raise RuntimeError(f"{self.label} ({self.serial}) has no color frame")
        frame = np.asanyarray(color_frame.get_data())
        cv2.putText(
            frame,
            f"{self.label} serial={self.serial}",
            (12, 28),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.7,
            (0, 255, 0),
            2,
            cv2.LINE_AA,
        )
        return frame

    def stop(self) -> None:
        self.pipeline.stop()


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="View two RealSense color streams side by side.")
    parser.add_argument("--left-label", default="camera_1")
    parser.add_argument("--left-serial", required=True)
    parser.add_argument("--right-label", default="camera_2")
    parser.add_argument("--right-serial", required=True)
    parser.add_argument("--width", type=int, default=640)
    parser.add_argument("--height", type=int, default=480)
    parser.add_argument("--fps", type=int, default=30)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    cameras = [
        Camera(args.left_label, args.left_serial, args.width, args.height, args.fps),
        Camera(args.right_label, args.right_serial, args.width, args.height, args.fps),
    ]
    try:
        for camera in cameras:
            camera.start()
            time.sleep(0.2)
        while True:
            frames = [camera.read() for camera in cameras]
            combined = np.hstack(frames)
            cv2.imshow("Dual RealSense Viewer", combined)
            key = cv2.waitKey(1) & 0xFF
            if key in (ord("q"), 27):
                break
    finally:
        for camera in cameras:
            try:
                camera.stop()
            except Exception:
                pass
        cv2.destroyAllWindows()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
