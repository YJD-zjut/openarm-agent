#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import os
import shlex
import subprocess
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
SRC_ROOT = REPO_ROOT / "src"
if str(SRC_ROOT) not in sys.path:
    sys.path.insert(0, str(SRC_ROOT))

from logger import setup_logger
from perception.planar_calibration import PlanarCalibration
from perception.yolo_detector import YOLODetector


OPENARM_WS = Path("/home/yjd/openarm_ws")
ACTIVATE = OPENARM_WS / "scripts" / "activate_openarm_ws.sh"
MOVE_TO_POSE = OPENARM_WS / "src" / "openarm_teleop" / "script" / "move_to_pose.py"
READ_TF_POSE = REPO_ROOT / "scripts" / "read_tf_pose.py"
VISUAL_TEMPLATE_IK = REPO_ROOT / "scripts" / "visual_template_joint_target.py"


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


def clamp_delta(value: float, limit: float) -> float:
    return max(-limit, min(limit, value))


def run_move_to_pose(
    x: float,
    y: float,
    z: float,
    frame_id: str,
    target_link: str,
    execute: bool,
    position_tolerance: float,
) -> None:
    parts = [
        "/usr/bin/python3",
        str(MOVE_TO_POSE),
        "right",
        f"{x:.6f}",
        f"{y:.6f}",
        f"{z:.6f}",
        "--frame-id",
        frame_id,
        "--orientation-mode",
        "preserve-current",
        "--target-link",
        target_link,
        "--position-tolerance",
        f"{position_tolerance:.4f}",
        "--orientation-tolerance",
        "0.12",
        "--yaw-tolerance",
        "0.25",
    ]
    if not execute:
        parts.append("--plan-only")
    shell_cmd = f"source {shlex.quote(str(ACTIVATE))} >/dev/null && " + " ".join(shlex.quote(p) for p in parts)
    print(f"$ {shell_cmd}")
    subprocess.run(["bash", "-lc", shell_cmd], check=True, cwd=REPO_ROOT)


def run_template_ik(
    x: float,
    y: float,
    z: float,
    template_point: str,
    execute: bool,
    max_template_delta_deg: float,
) -> None:
    parts = [
        "/usr/bin/python3",
        str(VISUAL_TEMPLATE_IK),
        "--arm-side",
        "right",
        "--template-point",
        template_point,
        "--target-link",
        "openarm_right_hand_tcp",
        "--x",
        f"{x:.6f}",
        "--y",
        f"{y:.6f}",
        "--z",
        f"{z:.6f}",
        "--move-duration",
        "8.0",
        "--settle-time",
        "3.0",
        "--position-weight",
        "40.0",
        "--orientation-weight",
        "3.0",
        "--regularization-weight",
        "0.8",
        "--max-template-delta-deg",
        f"{max_template_delta_deg:.2f}",
    ]
    if execute:
        parts.append("--execute")
    shell_cmd = f"source {shlex.quote(str(ACTIVATE))} >/dev/null && " + " ".join(shlex.quote(p) for p in parts)
    print(f"$ {shell_cmd}")
    subprocess.run(["bash", "-lc", shell_cmd], check=True, cwd=REPO_ROOT)


def read_current_tcp_xyz(frame_id: str, target_link: str) -> tuple[float, float, float]:
    parts = [
        "/usr/bin/python3",
        str(READ_TF_POSE),
        "--base-frame",
        frame_id,
        "--target-link",
        target_link,
    ]
    shell_cmd = f"source {shlex.quote(str(ACTIVATE))} >/dev/null && " + " ".join(shlex.quote(p) for p in parts)
    result = subprocess.run(
        ["bash", "-lc", shell_cmd],
        check=True,
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
    )
    payload = json.loads(result.stdout)
    x, y, z = payload["translation_xyz"]
    return float(x), float(y), float(z)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Small visual XY alignment from pregrasp_high.")
    parser.add_argument("--block", default="red_block")
    parser.add_argument("--num-frames", type=int, default=20)
    parser.add_argument("--width", type=int, default=640)
    parser.add_argument("--height", type=int, default=480)
    parser.add_argument("--fps", type=int, default=30)
    parser.add_argument("--frame-id", default="openarm_body_link0")
    parser.add_argument("--target-link", default="openarm_right_hand_tcp")
    parser.add_argument("--template-center-x", type=float, default=0.37858)
    parser.add_argument("--template-center-y", type=float, default=-0.14220)
    parser.add_argument("--gain", type=float, default=1.0)
    parser.add_argument("--max-dx", type=float, default=0.025)
    parser.add_argument("--max-dy", type=float, default=0.025)
    parser.add_argument("--deadband", type=float, default=0.005)
    parser.add_argument("--position-tolerance", type=float, default=0.020)
    parser.add_argument("--template-point", default="pregrasp_high")
    parser.add_argument("--max-template-delta-deg", type=float, default=15.0)
    parser.add_argument("--solver", choices=["template_ik", "pose"], default="template_ik")
    parser.add_argument("--execute-real", action="store_true")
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

    block_x, block_y = float(world_xy[0]), float(world_xy[1])
    raw_dx = (block_x - args.template_center_x) * args.gain
    raw_dy = (block_y - args.template_center_y) * args.gain
    if abs(raw_dx) < args.deadband:
        raw_dx = 0.0
    if abs(raw_dy) < args.deadband:
        raw_dy = 0.0
    dx = clamp_delta(raw_dx, args.max_dx)
    dy = clamp_delta(raw_dy, args.max_dy)

    tcp_x, tcp_y, tcp_z = read_current_tcp_xyz(args.frame_id, args.target_link)

    target_x = tcp_x + dx
    target_y = tcp_y + dy
    print(
        "visual align:",
        json.dumps(
            {
                "block_world_xy": [round(block_x, 4), round(block_y, 4)],
                "template_center": [args.template_center_x, args.template_center_y],
                "raw_delta_xy": [round(raw_dx, 4), round(raw_dy, 4)],
                "applied_delta_xy": [round(dx, 4), round(dy, 4)],
                "current_tcp_xyz": [round(tcp_x, 4), round(tcp_y, 4), round(tcp_z, 4)],
                "target_tcp_xyz": [round(target_x, 4), round(target_y, 4), round(tcp_z, 4)],
                "execute": bool(args.execute_real),
            },
            ensure_ascii=False,
        ),
    )
    if dx == 0.0 and dy == 0.0:
        print("Offset within deadband; no alignment move needed.")
        return 0
    if args.solver == "template_ik":
        run_template_ik(
            target_x,
            target_y,
            tcp_z,
            args.template_point,
            execute=bool(args.execute_real),
            max_template_delta_deg=args.max_template_delta_deg,
        )
    else:
        run_move_to_pose(
            target_x,
            target_y,
            tcp_z,
            args.frame_id,
            args.target_link,
            execute=bool(args.execute_real),
            position_tolerance=args.position_tolerance,
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
