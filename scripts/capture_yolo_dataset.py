#!/usr/bin/env python3
from __future__ import annotations

import argparse
import os
import sys
from datetime import datetime
from pathlib import Path


def sanitize_pythonpath() -> None:
    current = os.environ.get("PYTHONPATH", "")
    if not current:
        return
    filtered = [entry for entry in current.split(":") if entry and ".pydeps" not in entry]
    os.environ["PYTHONPATH"] = ":".join(filtered)
    sys.path[:] = [entry for entry in sys.path if ".pydeps" not in entry]


sanitize_pythonpath()

import cv2
import numpy as np
import pyrealsense2 as rs


def ensure_dataset_folders(root: Path) -> None:
    for relative in ("images/train", "images/val", "labels/train", "labels/val"):
        path = root / relative
        path.mkdir(parents=True, exist_ok=True)
        (path / ".gitkeep").touch(exist_ok=True)


def next_image_path(images_dir: Path, prefix: str) -> Path:
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    return images_dir / f"{prefix}_{timestamp}.jpg"


def draw_overlay(frame, split: str, saved_train: int, saved_val: int) -> None:
    lines = [
        f"Split: {split}",
        f"train saved: {saved_train}",
        f"val saved: {saved_val}",
        "Keys: t=train  v=val  q=quit",
    ]
    y = 28
    for line in lines:
        cv2.putText(frame, line, (16, y), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (40, 220, 40), 2)
        y += 28


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-root", default="/home/yjd/openarm_skill_graph_demo/datasets/block_yolo")
    parser.add_argument("--width", type=int, default=640)
    parser.add_argument("--height", type=int, default=480)
    parser.add_argument("--fps", type=int, default=30)
    parser.add_argument("--prefix", default="blocks")
    parser.add_argument("--split", choices=["train", "val"], default="train")
    args = parser.parse_args()

    root = Path(args.output_root)
    ensure_dataset_folders(root)

    pipeline = rs.pipeline()
    config = rs.config()
    config.enable_stream(rs.stream.color, args.width, args.height, rs.format.bgr8, args.fps)

    saved_train = 0
    saved_val = 0
    active_split = args.split

    started = False
    try:
        pipeline.start(config)
        started = True
        print(f"Capture started. output_root={root}")
        print("Press 't' to save to train, 'v' to save to val, 'q' to quit.")

        while True:
            frames = pipeline.wait_for_frames()
            color_frame = frames.get_color_frame()
            if not color_frame:
                continue

            image = np.asanyarray(color_frame.get_data())

            display = image.copy()
            draw_overlay(display, active_split, saved_train, saved_val)
            cv2.imshow("YOLO Dataset Capture", display)
            key = cv2.waitKey(1) & 0xFF

            if key == ord("q"):
                break
            if key == ord("t"):
                active_split = "train"
                image_path = next_image_path(root / "images" / "train", args.prefix)
                cv2.imwrite(str(image_path), image)
                saved_train += 1
                print(f"Saved train image: {image_path}")
            elif key == ord("v"):
                active_split = "val"
                image_path = next_image_path(root / "images" / "val", args.prefix)
                cv2.imwrite(str(image_path), image)
                saved_val += 1
                print(f"Saved val image: {image_path}")
    finally:
        if started:
            pipeline.stop()
        cv2.destroyAllWindows()

    print(f"Done. train={saved_train} val={saved_val}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
