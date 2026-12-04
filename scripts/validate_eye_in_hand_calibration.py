#!/usr/bin/env python3
from __future__ import annotations

import argparse
import os
import sys
import time
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from pathlib import Path
from typing import Any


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
        sys.path.append(user_site)


sanitize_python_path()
prioritize_system_cv2()

import cv2
import numpy as np
import pyrealsense2 as rs
import rclpy
import yaml
from scipy.spatial.transform import Rotation

REPO_ROOT = Path(__file__).resolve().parents[1]
SRC_ROOT = REPO_ROOT / "src"
if str(SRC_ROOT) not in sys.path:
    sys.path.insert(0, str(SRC_ROOT))

from calibration.calibration_target_detector import ChArUcoTargetDetector
from calibration.transform_utils import (
    compose_transforms,
    invert_transform,
    matrix_from_dict,
    relative_transform_error,
    transform_point,
)

from collect_eye_to_hand_data import JointStateFkPoseReader, TfPoseReader


@dataclass
class SimpleJoint:
    name: str
    joint_type: str
    parent: str
    child: str
    origin_xyz: list[float]
    origin_rpy: list[float]
    axis: list[float]


def load_yaml(path: Path) -> dict[str, Any]:
    return yaml.safe_load(path.read_text(encoding="utf-8")) or {}


def matrix_from_xyz_rpy(xyz: list[float], rpy: list[float]) -> np.ndarray:
    matrix = np.eye(4, dtype=np.float64)
    matrix[:3, :3] = Rotation.from_euler("xyz", rpy).as_matrix()
    matrix[:3, 3] = np.asarray(xyz, dtype=np.float64)
    return matrix


def matrix_from_axis_angle(axis: list[float], angle: float) -> np.ndarray:
    axis_vec = np.asarray(axis, dtype=np.float64)
    norm = np.linalg.norm(axis_vec)
    if norm < 1e-12:
        return np.eye(4, dtype=np.float64)
    matrix = np.eye(4, dtype=np.float64)
    matrix[:3, :3] = Rotation.from_rotvec(axis_vec / norm * angle).as_matrix()
    return matrix


def normalize_live_state_joints(path: Path, arm: str) -> dict[str, float]:
    payload = load_yaml(path)
    joints = payload.get("joints_rad")
    if not isinstance(joints, dict):
        raise RuntimeError(f"Missing joints_rad in {path}")
    prefix = "openarm_right_joint" if arm == "right" else "openarm_left_joint"
    normalized: dict[str, float] = {}
    for name, value in joints.items():
        key = str(name)
        if key.startswith("joint_"):
            normalized[f"{prefix}{key.split('_', 1)[1]}"] = float(value)
        normalized[key] = float(value)
    return normalized


class LiveStateFk:
    def __init__(self, urdf_path: Path, base_frame: str, ee_frame: str, arm: str, live_state_path: Path):
        self.child_to_joint = self._load_child_to_joint(urdf_path)
        self.base_frame = base_frame
        self.ee_frame = ee_frame
        self.arm = arm
        self.live_state_path = live_state_path

    @staticmethod
    def _load_child_to_joint(urdf_path: Path) -> dict[str, SimpleJoint]:
        root = ET.parse(urdf_path).getroot()
        child_to_joint: dict[str, SimpleJoint] = {}
        for joint_node in root.findall("joint"):
            parent_node = joint_node.find("parent")
            child_node = joint_node.find("child")
            if parent_node is None or child_node is None:
                continue
            origin_node = joint_node.find("origin")
            axis_node = joint_node.find("axis")
            origin_xyz = [0.0, 0.0, 0.0]
            origin_rpy = [0.0, 0.0, 0.0]
            axis = [0.0, 0.0, 1.0]
            if origin_node is not None:
                if origin_node.get("xyz"):
                    origin_xyz = [float(value) for value in origin_node.get("xyz", "").split()]
                if origin_node.get("rpy"):
                    origin_rpy = [float(value) for value in origin_node.get("rpy", "").split()]
            if axis_node is not None and axis_node.get("xyz"):
                axis = [float(value) for value in axis_node.get("xyz", "").split()]
            joint = SimpleJoint(
                name=joint_node.get("name", ""),
                joint_type=joint_node.get("type", "fixed"),
                parent=parent_node.get("link", ""),
                child=child_node.get("link", ""),
                origin_xyz=origin_xyz,
                origin_rpy=origin_rpy,
                axis=axis,
            )
            child_to_joint[joint.child] = joint
        return child_to_joint

    def read_base_ee(self) -> np.ndarray:
        return self._fk(normalize_live_state_joints(self.live_state_path, self.arm))

    def _fk(self, joint_positions: dict[str, float]) -> np.ndarray:
        chain: list[SimpleJoint] = []
        current = self.ee_frame
        while current != self.base_frame:
            joint = self.child_to_joint.get(current)
            if joint is None:
                raise RuntimeError(f"FK chain build failed: {self.base_frame} -> {self.ee_frame}")
            chain.append(joint)
            current = joint.parent
        transform = np.eye(4, dtype=np.float64)
        for joint in reversed(chain):
            transform = transform @ matrix_from_xyz_rpy(joint.origin_xyz, joint.origin_rpy)
            if joint.joint_type in ("revolute", "continuous"):
                transform = transform @ matrix_from_axis_angle(joint.axis, joint_positions.get(joint.name, 0.0))
        return transform


class RealSenseRGBD:
    def __init__(self, serial: str, width: int, height: int, fps: int):
        self.pipeline = rs.pipeline()
        self.config = rs.config()
        self.config.enable_device(serial)
        self.config.enable_stream(rs.stream.color, width, height, rs.format.bgr8, fps)
        self.config.enable_stream(rs.stream.depth, width, height, rs.format.z16, fps)
        self.align = rs.align(rs.stream.color)

    def __enter__(self):
        self.pipeline.start(self.config)
        for _ in range(10):
            self.pipeline.wait_for_frames(2000)
            time.sleep(0.02)
        return self

    def __exit__(self, exc_type, exc, tb):
        self.pipeline.stop()

    def read(self) -> tuple[np.ndarray, dict[str, Any]]:
        frames = self.pipeline.wait_for_frames(2000)
        aligned = self.align.process(frames)
        color_frame = aligned.get_color_frame()
        if not color_frame:
            raise RuntimeError("Missing color frame")
        image = np.asanyarray(color_frame.get_data())
        intr = color_frame.profile.as_video_stream_profile().intrinsics
        intrinsics = {
            "camera_matrix": [
                [intr.fx, 0.0, intr.ppx],
                [0.0, intr.fy, intr.ppy],
                [0.0, 0.0, 1.0],
            ],
            "dist_coeffs": list(intr.coeffs),
            "width": intr.width,
            "height": intr.height,
            "fx": intr.fx,
            "fy": intr.fy,
            "ppx": intr.ppx,
            "ppy": intr.ppy,
        }
        return image, intrinsics


def project_point(T_camera_base: np.ndarray, camera_matrix: np.ndarray, point_base: np.ndarray) -> tuple[int, int] | None:
    point_camera = transform_point(T_camera_base, point_base)
    if point_camera[2] <= 1e-6:
        return None
    u = camera_matrix[0, 0] * point_camera[0] / point_camera[2] + camera_matrix[0, 2]
    v = camera_matrix[1, 1] * point_camera[1] / point_camera[2] + camera_matrix[1, 2]
    return int(round(u)), int(round(v))


def draw_label(image: np.ndarray, text: str, xy: tuple[int, int], color: tuple[int, int, int]) -> None:
    cv2.circle(image, xy, 7, color, 2, cv2.LINE_AA)
    cv2.putText(image, text, (xy[0] + 8, xy[1] - 8), cv2.FONT_HERSHEY_SIMPLEX, 0.55, color, 2, cv2.LINE_AA)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Validate wrist eye-in-hand calibration with live RealSense frames.")
    parser.add_argument("--calibration", required=True)
    parser.add_argument("--serial", required=True)
    parser.add_argument("--arm", choices=["left", "right"], default="right")
    parser.add_argument("--base-frame", default="openarm_body_link0")
    parser.add_argument("--ee-frame", default="openarm_right_hand_tcp")
    parser.add_argument("--live-state-file", default="/tmp/openarm_right_arm_live_state.yaml")
    parser.add_argument(
        "--pose-source",
        choices=["live_state", "tf", "joint_state_fk", "auto"],
        default="live_state",
        help="Robot pose source for T_base_ee. Use tf when validating data collected with --disable-live-state.",
    )
    parser.add_argument("--urdf", default="/home/yjd/openarm_ws/generated/v10_bimanual.urdf")
    parser.add_argument("--width", type=int, default=640)
    parser.add_argument("--height", type=int, default=480)
    parser.add_argument("--fps", type=int, default=30)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    calib = load_yaml(Path(args.calibration))
    T_ee_camera = matrix_from_dict(calib["calibration"]["T_ee_camera"])
    T_base_target_calib = matrix_from_dict(calib["calibration"]["T_base_target"])
    charuco_cfg = calib.get("charuco") or {
        "squares_x": 5,
        "squares_y": 7,
        "square_length_m": 0.030,
        "marker_length_m": 0.022,
        "dictionary": "DICT_5X5_100",
    }
    detector = ChArUcoTargetDetector(
        squares_x=int(charuco_cfg.get("squares_x", 5)),
        squares_y=int(charuco_cfg.get("squares_y", 7)),
        square_length=float(charuco_cfg.get("square_length_m", 0.030)),
        marker_length=float(charuco_cfg.get("marker_length_m", 0.022)),
        dictionary_name=charuco_cfg.get("dictionary", "DICT_5X5_100"),
    )
    live_fk = None
    tf_reader = None
    joint_state_fk = None
    ros_started = False
    if args.pose_source == "live_state":
        live_fk = LiveStateFk(
            urdf_path=Path(args.urdf),
            base_frame=args.base_frame,
            ee_frame=args.ee_frame,
            arm=args.arm,
            live_state_path=Path(args.live_state_file),
        )
    else:
        rclpy.init(args=None)
        ros_started = True
        if args.pose_source in ("tf", "auto"):
            tf_reader = TfPoseReader(args.base_frame, args.ee_frame)
        if args.pose_source in ("joint_state_fk", "auto"):
            joint_state_fk = JointStateFkPoseReader(args.base_frame, args.ee_frame)

    def read_base_ee() -> np.ndarray:
        if live_fk is not None:
            return live_fk.read_base_ee()
        errors: list[str] = []
        if tf_reader is not None:
            try:
                rclpy.spin_once(tf_reader, timeout_sec=0.02)
                return tf_reader.lookup_transform_matrix()
            except Exception as exc:
                errors.append(f"TF={exc}")
        if joint_state_fk is not None:
            try:
                rclpy.spin_once(joint_state_fk, timeout_sec=0.05)
                return joint_state_fk.lookup_transform_matrix()
            except Exception as exc:
                errors.append(f"joint_state_fk={exc}")
        raise RuntimeError("; ".join(errors) if errors else "No pose source configured")

    window = "Wrist Eye-In-Hand Validation"
    try:
        with RealSenseRGBD(args.serial, args.width, args.height, args.fps) as camera:
            while True:
                image, intrinsics = camera.read()
                camera_matrix = np.asarray(intrinsics["camera_matrix"], dtype=np.float64)
                output = image.copy()
                try:
                    T_base_ee = read_base_ee()
                    T_base_camera = compose_transforms(T_base_ee, T_ee_camera)
                    T_camera_base = invert_transform(T_base_camera)
                    tcp_px = project_point(T_camera_base, camera_matrix, T_base_ee[:3, 3])
                    target_px = project_point(T_camera_base, camera_matrix, T_base_target_calib[:3, 3])
                    if tcp_px is not None:
                        draw_label(output, "tcp", tcp_px, (255, 0, 255))
                    if target_px is not None:
                        draw_label(output, "calib_target", target_px, (0, 255, 255))
                except Exception as exc:
                    cv2.putText(output, f"Pose error: {exc}", (12, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (0, 0, 255), 2)
                    T_base_ee = None
                    T_base_camera = None

                detection = detector.detect(image, intrinsics)
                if detection["success"]:
                    output = detection["debug_image"]
                    if T_base_ee is not None:
                        T_base_target_live = compose_transforms(T_base_ee, T_ee_camera, detection["T_camera_target"])
                        trans_err, rot_err = relative_transform_error(T_base_target_live, T_base_target_calib)
                        cv2.putText(
                            output,
                            f"target err: {trans_err*1000:.1f}mm {rot_err:.2f}deg",
                            (12, 28),
                            cv2.FONT_HERSHEY_SIMPLEX,
                            0.65,
                            (0, 255, 0),
                            2,
                            cv2.LINE_AA,
                        )
                else:
                    cv2.putText(output, "ChArUco: not detected", (12, 28), cv2.FONT_HERSHEY_SIMPLEX, 0.65, (0, 0, 255), 2)

                if T_base_ee is not None:
                    T_base_camera = compose_transforms(T_base_ee, T_ee_camera)
                    T_camera_base = invert_transform(T_base_camera)
                    tcp_px = project_point(T_camera_base, camera_matrix, T_base_ee[:3, 3])
                    target_px = project_point(T_camera_base, camera_matrix, T_base_target_calib[:3, 3])
                    if tcp_px is not None:
                        draw_label(output, "tcp", tcp_px, (255, 0, 255))
                    if target_px is not None:
                        draw_label(output, "fixed_target", target_px, (0, 255, 255))

                cv2.putText(
                    output,
                    "Board must stay fixed from collection | magenta=tcp yellow=fixed_target | q/Esc quit",
                    (12, output.shape[0] - 16),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.55,
                    (0, 255, 0),
                    2,
                    cv2.LINE_AA,
                )
                cv2.imshow(window, output)
                key = cv2.waitKey(1) & 0xFF
                if key in (ord("q"), 27):
                    break
    finally:
        cv2.destroyAllWindows()
        for node in (tf_reader, joint_state_fk):
            if node is not None:
                node.destroy_node()
        if ros_started:
            rclpy.shutdown()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
