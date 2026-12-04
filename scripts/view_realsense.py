#!/usr/bin/env python3
from __future__ import annotations

import argparse
import time

import cv2
import numpy as np
import pyrealsense2 as rs


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="View one RealSense color stream.")
    parser.add_argument("--serial", required=True)
    parser.add_argument("--label", default="realsense")
    parser.add_argument("--width", type=int, default=640)
    parser.add_argument("--height", type=int, default=480)
    parser.add_argument("--fps", type=int, default=30)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    pipeline = rs.pipeline()
    config = rs.config()
    config.enable_device(args.serial)
    config.enable_stream(rs.stream.color, args.width, args.height, rs.format.bgr8, args.fps)
    profile = pipeline.start(config)
    device = profile.get_device()
    name = device.get_info(rs.camera_info.name)

    try:
        for _ in range(10):
            pipeline.wait_for_frames(2000)
            time.sleep(0.02)

        while True:
            frames = pipeline.wait_for_frames(2000)
            color_frame = frames.get_color_frame()
            if not color_frame:
                continue
            image = np.asanyarray(color_frame.get_data())
            cv2.putText(
                image,
                f"{args.label} | {name} | serial={args.serial}",
                (12, 28),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.65,
                (0, 255, 0),
                2,
                cv2.LINE_AA,
            )
            cv2.putText(
                image,
                "q/Esc quit",
                (12, image.shape[0] - 16),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.6,
                (0, 255, 0),
                2,
                cv2.LINE_AA,
            )
            cv2.imshow("RealSense Viewer", image)
            key = cv2.waitKey(1) & 0xFF
            if key in (ord("q"), 27):
                break
    finally:
        pipeline.stop()
        cv2.destroyAllWindows()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
