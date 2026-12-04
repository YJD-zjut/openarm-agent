#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import os
import shlex
import subprocess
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


def in_window(x: float, y: float, center_x: float, center_y: float, tol_x: float, tol_y: float) -> bool:
    return abs(float(x) - float(center_x)) <= float(tol_x) and abs(float(y) - float(center_y)) <= float(tol_y)


def run_template_grasp(start_from_current: bool) -> None:
    script = REPO_ROOT / "scripts" / "run_template_grasp.py"
    activate = Path("/home/yjd/openarm_ws/scripts/activate_openarm_ws.sh")
    parts = ["/usr/bin/python3", str(script), "--execute-real"]
    if start_from_current:
        parts.append("--start-from-current")
    shell_cmd = f"source {shlex.quote(str(activate))} >/dev/null && " + " ".join(shlex.quote(p) for p in parts)
    subprocess.run(["bash", "-lc", shell_cmd], check=True, cwd=REPO_ROOT)


def move_to_open_pregrasp(start_from_current: bool) -> None:
    script = REPO_ROOT / "scripts" / "move_to_open_pregrasp_for_calibration.py"
    activate = Path("/home/yjd/openarm_ws/scripts/activate_openarm_ws.sh")
    parts = ["/usr/bin/python3", str(script), "--execute-real"]
    if start_from_current:
        parts.append("--start-from-current")
    shell_cmd = f"source {shlex.quote(str(activate))} >/dev/null && " + " ".join(shlex.quote(p) for p in parts)
    subprocess.run(["bash", "-lc", shell_cmd], check=True, cwd=REPO_ROOT)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="YOLO-gated template grasp: detect block, then run validated grasp template.")
    parser.add_argument("--block", default="red_block")
    parser.add_argument("--num-frames", type=int, default=20)
    parser.add_argument("--width", type=int, default=640)
    parser.add_argument("--height", type=int, default=480)
    parser.add_argument("--fps", type=int, default=30)
    parser.add_argument("--center-x", type=float, default=0.37858)
    parser.add_argument("--center-y", type=float, default=-0.14220)
    parser.add_argument("--tol-x", type=float, default=0.01)
    parser.add_argument("--tol-y", type=float, default=0.01)
    parser.add_argument("--execute-real", action="store_true")
    parser.add_argument("--start-from-current", action="store_true")
    parser.add_argument(
        "--debug-stop-at-pregrasp",
        action="store_true",
        help="After visual gate, move to open pregrasp and re-detect, but do not close gripper.",
    )
    parser.add_argument("--manual-confirm", action=argparse.BooleanOptionalAction, default=True)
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
    x, y = float(world_xy[0]), float(world_xy[1])
    ok = in_window(x, y, args.center_x, args.center_y, args.tol_x, args.tol_y)
    print(
        "visual gate:",
        json.dumps(
            {
                "block": args.block,
                "world_xy": [round(x, 4), round(y, 4)],
                "confidence": round(float(detection.get("confidence", 0.0)), 4),
                "center": [args.center_x, args.center_y],
                "tolerance": [args.tol_x, args.tol_y],
                "inside": ok,
            },
            ensure_ascii=False,
        ),
    )
    if not ok:
        print("Block is outside the validated template grasp window. Move the block or retune the window.")
        return 1
    if not args.execute_real:
        print("Visual gate passed. Add --execute-real to run the grasp template.")
        return 0
    if args.manual_confirm:
        answer = input("Visual gate passed. Execute template grasp? [y/N]: ").strip().lower()
        if answer not in {"y", "yes"}:
            print("Manual confirmation rejected.")
            return 1
    if args.debug_stop_at_pregrasp:
        move_to_open_pregrasp(start_from_current=args.start_from_current)
        detection_after = detect_best(args.block, args.num_frames, args.width, args.height, args.fps)
        logger.info("Detection after open pregrasp: %s", json.dumps(detection_after, ensure_ascii=False))
        world_xy_after = detection_after.get("world_xy") if detection_after.get("visible", False) else None
        if world_xy_after is None:
            print("after_pregrasp:", json.dumps({"visible": False}, ensure_ascii=False))
            return 1
        ax, ay = float(world_xy_after[0]), float(world_xy_after[1])
        after_ok = in_window(ax, ay, args.center_x, args.center_y, args.tol_x, args.tol_y)
        print(
            "after_pregrasp:",
            json.dumps(
                {
                    "world_xy": [round(ax, 4), round(ay, 4)],
                    "center": [args.center_x, args.center_y],
                    "delta_cm": [round((ax - args.center_x) * 100.0, 2), round((ay - args.center_y) * 100.0, 2)],
                    "inside": after_ok,
                },
                ensure_ascii=False,
            ),
        )
        print("Debug stop: gripper remains open; no close/lift executed.")
        return 0 if after_ok else 1
    run_template_grasp(start_from_current=args.start_from_current)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
