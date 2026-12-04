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

from logger import setup_logger
from perception.planar_calibration import PlanarCalibration
from perception.yolo_detector import YOLODetector
from robot.openarm_client import OpenArmClient


def load_yaml(name: str) -> dict:
    return yaml.safe_load((REPO_ROOT / "config" / name).read_text(encoding="utf-8"))


def str_to_bool(value: str | bool) -> bool:
    if isinstance(value, bool):
        return value
    lowered = value.lower()
    if lowered in {"1", "true", "yes", "y", "on"}:
        return True
    if lowered in {"0", "false", "no", "n", "off"}:
        return False
    raise argparse.ArgumentTypeError(f"Invalid boolean value: {value}")


def resolve_visual_hover_z(
    robot_cfg: dict,
    calibration: PlanarCalibration,
    target_xy: list[float] | tuple[float, float] | None = None,
    hover_offset_override: float | None = None,
    target_z_override: float | None = None,
) -> float:
    if target_z_override is not None:
        return float(target_z_override)
    eye_cfg = calibration.payload.get("eye_to_hand", {})
    plane_model = eye_cfg.get("workspace_plane", {}) or {}
    plane_z = float(eye_cfg.get("workspace_plane_z_m", robot_cfg.get("approach_z", 0.18)))
    hover_offset = (
        float(hover_offset_override)
        if hover_offset_override is not None
        else float(robot_cfg.get("scene", {}).get("hover_offset_z", 0.08))
    )
    block_height = float(robot_cfg.get("scene", {}).get("grasp_offset_z", 0.04))
    if plane_model.get("enabled", False):
        if target_xy is not None:
            local_z = calibration.workspace_z_at(float(target_xy[0]), float(target_xy[1]))
            if local_z is not None:
                return local_z + block_height + hover_offset
        return plane_z + block_height + hover_offset
    return robot_cfg.get("approach_z", 0.18)


def resolve_grasp_center_target_xy(
    robot_cfg: dict,
    block_xy: list[float] | tuple[float, float],
    logger,
) -> tuple[float, float]:
    compensation = robot_cfg.get("grasp_center_compensation", {}) or {}
    if not compensation.get("enabled", False):
        return float(block_xy[0]), float(block_xy[1])

    offset_cfg = compensation.get("offset_in_tcp", {}) or {}
    offset_tcp = np.asarray(
        [
            float(offset_cfg.get("x", 0.0)),
            float(offset_cfg.get("y", 0.0)),
            float(offset_cfg.get("z", 0.0)),
        ],
        dtype=np.float64,
    )
    if float(np.linalg.norm(offset_tcp)) < 1e-9:
        logger.info("Grasp center compensation enabled with zero offset.")
        return float(block_xy[0]), float(block_xy[1])

    base_frame = str(robot_cfg.get("moveit_pose_frame", "openarm_body_link0"))
    target_link = str(robot_cfg.get("moveit_target_link", f"openarm_{robot_cfg.get('arm_side', 'right')}_hand_tcp"))
    helper = REPO_ROOT / "scripts" / "read_tf_rotation.py"
    activate = Path(robot_cfg["openarm_ws"]) / "scripts" / "activate_openarm_ws.sh"
    shell_cmd = (
        f"source {shlex.quote(str(activate))} >/dev/null && "
        f"/usr/bin/python3 {shlex.quote(str(helper))} "
        f"--base-frame {shlex.quote(base_frame)} --target-link {shlex.quote(target_link)}"
    )
    result = subprocess.run(["bash", "-lc", shell_cmd], check=True, capture_output=True, text=True)
    rotation_base_tcp = np.asarray(json.loads(result.stdout)["rotation_matrix"], dtype=np.float64)

    offset_base = rotation_base_tcp @ offset_tcp
    target_x = float(block_xy[0]) - float(offset_base[0])
    target_y = float(block_xy[1]) - float(offset_base[1])
    logger.info(
        "Grasp center compensation | block_xy=(%.4f, %.4f) offset_tcp=%s offset_base_xy=(%.4f, %.4f) tcp_target_xy=(%.4f, %.4f)",
        float(block_xy[0]),
        float(block_xy[1]),
        [round(float(v), 4) for v in offset_tcp],
        float(offset_base[0]),
        float(offset_base[1]),
        target_x,
        target_y,
    )
    return target_x, target_y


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


def draw_detection(frame: np.ndarray, detection: dict) -> np.ndarray:
    output = frame.copy()
    if detection.get("visible", False):
        x, y, w, h = detection["bbox"]
        x1, y1, x2, y2 = int(round(x)), int(round(y)), int(round(x + w)), int(round(y + h))
        cv2.rectangle(output, (x1, y1), (x2, y2), (40, 220, 40), 2)
        u, v = detection["pixel_center"]
        cv2.circle(output, (int(round(u)), int(round(v))), 4, (40, 220, 40), -1)
        world_xy = detection.get("world_xy")
        label = f"{detection['class_name']} {detection['confidence']:.2f}"
        if world_xy is not None:
            label += f" ({world_xy[0]:.3f}, {world_xy[1]:.3f})"
        cv2.putText(output, label, (x1, max(24, y1 - 8)), cv2.FONT_HERSHEY_SIMPLEX, 0.65, (40, 220, 40), 2)
    else:
        cv2.putText(output, "Target block not detected", (24, 36), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (40, 40, 220), 2)
    cv2.putText(
        output,
        "Keys: q=quit  p=print  e/space=use current detection",
        (16, 28),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.65,
        (40, 220, 40),
        2,
    )
    return output


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--block", default="red_block")
    parser.add_argument("--camera", default="0")
    parser.add_argument("--serial", default=None, help="Optional RealSense serial, e.g. chest D415 035622061159.")
    parser.add_argument("--mode", choices=["mock", "real"], default="real")
    parser.add_argument("--dry_run", action="store_true")
    parser.add_argument("--execute-real", action="store_true")
    parser.add_argument("--manual_confirm", type=str_to_bool, default=True)
    parser.add_argument(
        "--skip-ready-check",
        action="store_true",
        help="Skip legacy ready-pose preflight when using safe_motion current-state wrapping.",
    )
    parser.add_argument("--width", type=int, default=640)
    parser.add_argument("--height", type=int, default=480)
    parser.add_argument("--fps", type=int, default=30)
    parser.add_argument("--num-frames", type=int, default=10)
    parser.add_argument("--headless", action="store_true")
    parser.add_argument(
        "--hover-offset-z",
        type=float,
        default=None,
        help="Override hover offset above block top, in meters.",
    )
    parser.add_argument(
        "--target-z",
        type=float,
        default=None,
        help="Override final target z directly, in meters.",
    )
    args = parser.parse_args()

    logger = setup_logger()
    assembly_cfg = load_yaml("assembly_objects.yaml")
    perception_cfg = load_yaml("perception_config.yaml")
    robot_cfg = load_yaml("robot_config.yaml")["robot"]

    robot_cfg["mode"] = args.mode
    robot_cfg["execute_commands"] = bool(args.execute_real and not args.dry_run)
    if args.skip_ready_check:
        robot_cfg.setdefault("safety", {})["require_ready_pose"] = False
    robot = OpenArmClient(robot_cfg, logger)

    detector_cfg = dict(perception_cfg["perception"])
    detector_cfg.setdefault("yolo", {})
    detector_cfg["yolo"]["allow_mock_if_missing"] = False
    detector_cfg["repo_root"] = str(REPO_ROOT)
    calibration = PlanarCalibration(REPO_ROOT / detector_cfg["calibration"]["calibration_file"])
    detector = YOLODetector(assembly_cfg, detector_cfg, calibration)
    visual_hover_z = resolve_visual_hover_z(
        robot_cfg,
        calibration,
        hover_offset_override=args.hover_offset_z,
        target_z_override=args.target_z,
    )
    plane_z = perception_cfg["perception"]["calibration"].get("workspace_plane_z_m")
    if plane_z is None:
        plane_z = calibration.payload.get("eye_to_hand", {}).get("workspace_plane_z_m")

    if args.block not in assembly_cfg["objects"]:
        raise SystemExit(f"Unknown block: {args.block}")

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

    selected_frame = None
    selected_detection = None
    last_frame = None
    last_detection = None
    best_frame = None
    best_detection = None
    try:
        for _ in range(max(1, args.num_frames)):
            frame = capture.read()
            detections = detector.detect_blocks([args.block], image=frame)
            detection = detections[args.block]
            last_frame = frame.copy()
            last_detection = detection
            if detection.get("visible", False) and (
                best_detection is None or float(detection.get("confidence", 0.0)) > float(best_detection.get("confidence", 0.0))
            ):
                best_frame = frame.copy()
                best_detection = detection
            if args.headless:
                continue
            display = draw_detection(frame, detection)
            cv2.imshow("Visual Move To Block", display)
            key = cv2.waitKey(1) & 0xFF
            if key == ord("q"):
                break
            if key == ord("p"):
                logger.info("Detection: %s", json.dumps(detection, ensure_ascii=False))
            if key in (ord("e"), ord(" "), 13):
                selected_frame = frame.copy()
                selected_detection = detection
                break
    finally:
        capture.stop()

    detection = selected_detection if selected_detection is not None else best_detection
    if detection is None:
        detection = last_detection
    frame = selected_frame if selected_frame is not None else best_frame
    if frame is None:
        frame = last_frame

    logger.info("Capture mode: %s", capture_mode)
    logger.info("Workspace plane z: %s", plane_z)
    logger.info("Visual hover z: %s", visual_hover_z)
    logger.info("Detection: %s", json.dumps(detection, ensure_ascii=False))

    if not args.headless and frame is not None and detection is not None:
        preview = draw_detection(frame, detection)
        cv2.imshow("Visual Move To Block", preview)
        cv2.waitKey(300)

    if detection is None or not detection.get("visible", False):
        print("Target block was not detected. Abort.")
        cv2.destroyAllWindows()
        return 1
    if detection.get("world_xy") is None:
        print("Detected block has no world_xy. Abort.")
        cv2.destroyAllWindows()
        return 1

    if args.mode == "real":
        robot.connect()
        try:
            preflight_ok, _, preflight_error = robot.preflight_check(dry_run=bool(args.dry_run or not args.execute_real))
            if not preflight_ok:
                if not args.headless:
                    cv2.destroyAllWindows()
                return 1
            if args.manual_confirm and args.execute_real and not args.dry_run:
                if input(f"Move above detected {args.block}? [y/N]: ").strip().lower() not in {"y", "yes"}:
                    print("Manual confirmation rejected.")
                    if not args.headless:
                        cv2.destroyAllWindows()
                    return 1
            block_xy = detection["world_xy"]
            x, y = resolve_grasp_center_target_xy(robot_cfg, block_xy, logger)
            target_hover_z = resolve_visual_hover_z(
                robot_cfg,
                calibration,
                target_xy=(x, y),
                hover_offset_override=args.hover_offset_z,
                target_z_override=args.target_z,
            )
            logger.info("Target-local visual hover z: %s", target_hover_z)
            robot.move_to_pose_xyz(float(x), float(y), float(target_hover_z), note=f"visual move to {args.block}")
        finally:
            robot.disconnect()

    if not args.headless:
        cv2.destroyAllWindows()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
