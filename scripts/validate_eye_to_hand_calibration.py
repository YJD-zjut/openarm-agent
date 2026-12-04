#!/usr/bin/env python3
from __future__ import annotations

import argparse
import os
import sys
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
import yaml

REPO_ROOT = Path(__file__).resolve().parents[1]
SRC_ROOT = REPO_ROOT / "src"
if str(SRC_ROOT) not in sys.path:
    sys.path.insert(0, str(SRC_ROOT))

from calibration.calibration_target_detector import ChArUcoTargetDetector
from calibration.transform_utils import matrix_from_dict, transform_point


@dataclass
class SimpleJoint:
    name: str
    joint_type: str
    parent: str
    child: str
    origin_xyz: list[float]
    origin_rpy: list[float]
    axis: list[float]


def matrix_from_xyz_rpy(xyz: list[float], rpy: list[float]) -> np.ndarray:
    roll, pitch, yaw = rpy
    cr, sr = np.cos(roll), np.sin(roll)
    cp, sp = np.cos(pitch), np.sin(pitch)
    cy, sy = np.cos(yaw), np.sin(yaw)
    rx = np.asarray([[1.0, 0.0, 0.0], [0.0, cr, -sr], [0.0, sr, cr]], dtype=np.float64)
    ry = np.asarray([[cp, 0.0, sp], [0.0, 1.0, 0.0], [-sp, 0.0, cp]], dtype=np.float64)
    rz = np.asarray([[cy, -sy, 0.0], [sy, cy, 0.0], [0.0, 0.0, 1.0]], dtype=np.float64)
    matrix = np.eye(4, dtype=np.float64)
    matrix[:3, :3] = rz @ ry @ rx
    matrix[:3, 3] = np.asarray(xyz, dtype=np.float64)
    return matrix


def matrix_from_axis_angle(axis: list[float], angle: float) -> np.ndarray:
    axis_vec = np.asarray(axis, dtype=np.float64)
    norm = np.linalg.norm(axis_vec)
    if norm < 1e-12:
        return np.eye(4, dtype=np.float64)
    x, y, z = axis_vec / norm
    c = np.cos(angle)
    s = np.sin(angle)
    one_c = 1.0 - c
    matrix = np.eye(4, dtype=np.float64)
    matrix[:3, :3] = np.asarray(
        [
            [c + x * x * one_c, x * y * one_c - z * s, x * z * one_c + y * s],
            [y * x * one_c + z * s, c + y * y * one_c, y * z * one_c - x * s],
            [z * x * one_c - y * s, z * y * one_c + x * s, c + z * z * one_c],
        ],
        dtype=np.float64,
    )
    return matrix


def load_live_state_joints(path: Path, arm: str) -> dict[str, float]:
    payload = load_yaml(path)
    joints = payload.get("joints_rad") or {}
    prefix = "openarm_right_joint" if arm == "right" else "openarm_left_joint"
    normalized: dict[str, float] = {}
    for name, value in joints.items():
        key = str(name)
        if key.startswith("joint_"):
            normalized[f"{prefix}{key.split('_', 1)[1]}"] = float(value)
        normalized[key] = float(value)
    return normalized


class LiveStateFkProjector:
    def __init__(self, urdf_path: Path, live_state_path: Path, arm: str, base_frame: str, target_links: list[str]):
        self.child_to_joint = self._load_child_to_joint(urdf_path)
        self.live_state_path = live_state_path
        self.arm = arm
        self.base_frame = base_frame
        self.target_links = target_links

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

    def target_points_base(self) -> dict[str, np.ndarray]:
        joint_positions = load_live_state_joints(self.live_state_path, self.arm)
        return {link: self._fk(link, joint_positions)[:3, 3].copy() for link in self.target_links}

    def _fk(self, target_link: str, joint_positions: dict[str, float]) -> np.ndarray:
        chain = []
        current = target_link
        while current != self.base_frame:
            joint = self.child_to_joint.get(current)
            if joint is None:
                raise RuntimeError(f"FK chain build failed: {self.base_frame} -> {target_link}")
            chain.append(joint)
            current = joint.parent
        transform = np.eye(4, dtype=np.float64)
        for joint in reversed(chain):
            transform = transform @ matrix_from_xyz_rpy(joint.origin_xyz, joint.origin_rpy)
            if joint.joint_type in ("revolute", "continuous"):
                transform = transform @ matrix_from_axis_angle(joint.axis, joint_positions.get(joint.name, 0.0))
        return transform


def load_yaml(path: Path) -> dict[str, Any]:
    return yaml.safe_load(path.read_text(encoding="utf-8")) or {}


def default_session_config() -> dict[str, Any]:
    return {
        "camera": {
            "camera_name": "chest_d435",
            "camera_frame": "d435_color_optical_frame",
            "width": 640,
            "height": 480,
            "fps": 30,
        },
        "charuco": {
            "squares_x": 5,
            "squares_y": 7,
            "square_length_m": 0.030,
            "marker_length_m": 0.022,
            "dictionary": "DICT_5X5_100",
        },
    }


def normalize_session_config(payload: dict[str, Any]) -> dict[str, Any]:
    config = default_session_config()
    for section in ("camera", "charuco"):
        config[section].update(payload.get(section, {}))
    calibration = payload.get("calibration", {})
    if calibration:
        config["camera"]["camera_name"] = calibration.get("camera_name", config["camera"]["camera_name"])
        config["camera"]["camera_frame"] = calibration.get("camera_frame", config["camera"]["camera_frame"])
    return config


class ValidationApp:
    def __init__(
        self,
        calibration_path: Path,
        camera_name: str,
        base_frame: str,
        arm: str,
        config_path: Path,
        serial: str | None = None,
        fk_projector: LiveStateFkProjector | None = None,
    ):
        self.calibration_payload = load_yaml(calibration_path)
        self.T_base_camera = matrix_from_dict(self.calibration_payload["calibration"]["T_base_camera"])
        config = normalize_session_config(load_yaml(config_path))
        self.camera_cfg = config["camera"]
        self.charuco_cfg = config["charuco"]
        self.detector = ChArUcoTargetDetector(
            squares_x=int(self.charuco_cfg["squares_x"]),
            squares_y=int(self.charuco_cfg["squares_y"]),
            square_length=float(self.charuco_cfg["square_length_m"]),
            marker_length=float(self.charuco_cfg["marker_length_m"]),
            dictionary_name=self.charuco_cfg["dictionary"],
        )
        self.camera_name = camera_name
        self.serial = serial
        self.base_frame = base_frame
        self.arm = arm
        self.fk_projector = fk_projector
        self.pipeline = rs.pipeline()
        self.config = rs.config()
        if serial:
            self.config.enable_device(serial)
        self.config.enable_stream(
            rs.stream.color,
            int(self.camera_cfg["width"]),
            int(self.camera_cfg["height"]),
            rs.format.bgr8,
            int(self.camera_cfg["fps"]),
        )
        self.config.enable_stream(
            rs.stream.depth,
            int(self.camera_cfg["width"]),
            int(self.camera_cfg["height"]),
            rs.format.z16,
            int(self.camera_cfg["fps"]),
        )
        self.align = rs.align(rs.stream.color)
        self.depth_scale = None
        self.latest_color = None
        self.latest_depth = None
        self.latest_intrinsics = None
        self.last_point = None

    def start(self) -> None:
        profile = self.pipeline.start(self.config)
        self.depth_scale = float(profile.get_device().first_depth_sensor().get_depth_scale())
        for _ in range(10):
            try:
                self.pipeline.wait_for_frames(2000)
            except RuntimeError:
                continue
        cv2.namedWindow("Eye-to-hand validation")
        cv2.setMouseCallback("Eye-to-hand validation", self.on_mouse)

    def stop(self) -> None:
        self.pipeline.stop()
        cv2.destroyAllWindows()

    def on_mouse(self, event, x, y, _flags, _param) -> None:
        if event != cv2.EVENT_LBUTTONDOWN or self.latest_depth is None or self.latest_intrinsics is None:
            return
        self.report_pixel(x, y)

    def read(self) -> tuple[np.ndarray, np.ndarray, dict[str, Any]]:
        last_error = None
        for _ in range(5):
            try:
                frames = self.pipeline.wait_for_frames(3000)
                break
            except RuntimeError as exc:
                last_error = exc
                continue
        else:
            raise RuntimeError(f"Failed to receive D435 frames after retries: {last_error}")
        aligned = self.align.process(frames)
        color_frame = aligned.get_color_frame()
        depth_frame = aligned.get_depth_frame()
        if not color_frame or not depth_frame:
            raise RuntimeError("Aligned D435 frame is missing color or depth stream")
        color = np.asanyarray(color_frame.get_data())
        depth = np.asanyarray(depth_frame.get_data())
        intr = color_frame.profile.as_video_stream_profile().intrinsics
        intrinsics = {
            "camera_matrix": [
                [intr.fx, 0.0, intr.ppx],
                [0.0, intr.fy, intr.ppy],
                [0.0, 0.0, 1.0],
            ],
            "dist_coeffs": list(intr.coeffs),
            "fx": intr.fx,
            "fy": intr.fy,
            "ppx": intr.ppx,
            "ppy": intr.ppy,
        }
        return color, depth, intrinsics

    def report_pixel(self, u: int, v: int) -> None:
        depth_window = 3
        half = depth_window // 2
        patch = self.latest_depth[max(0, v - half): v + half + 1, max(0, u - half): u + half + 1]
        valid = patch[patch > 0]
        if valid.size == 0:
            print(f"Invalid depth at pixel ({u}, {v}); refusing to emit a fake base coordinate.", flush=True)
            return
        depth_m = float(np.median(valid) * self.depth_scale)
        fx = self.latest_intrinsics["fx"]
        fy = self.latest_intrinsics["fy"]
        ppx = self.latest_intrinsics["ppx"]
        ppy = self.latest_intrinsics["ppy"]
        x = (u - ppx) * depth_m / fx
        y = (v - ppy) * depth_m / fy
        z = depth_m
        point_camera = np.asarray([x, y, z], dtype=np.float64)
        point_base = transform_point(self.T_base_camera, point_camera)
        self.last_point = (u, v, depth_m, point_camera, point_base)
        print(f"pixel=({u}, {v}) depth_m={depth_m:.4f}", flush=True)
        print(f"P_camera={point_camera.tolist()}", flush=True)
        print(f"P_base={point_base.tolist()}", flush=True)
        print(
            f"Validation note: arm={self.arm} base_frame={self.base_frame}. "
            "This script only reports the transformed point and does not execute grasping.",
            flush=True,
        )

    def draw_fk_projection(self, display: np.ndarray) -> None:
        if self.fk_projector is None or self.latest_intrinsics is None:
            return
        try:
            points_base = self.fk_projector.target_points_base()
        except Exception as exc:
            cv2.putText(
                display,
                f"FK projection failed: {exc}",
                (10, 96),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.5,
                (0, 0, 255),
                1,
                cv2.LINE_AA,
            )
            return
        T_camera_base = np.linalg.inv(self.T_base_camera)
        fx = self.latest_intrinsics["fx"]
        fy = self.latest_intrinsics["fy"]
        ppx = self.latest_intrinsics["ppx"]
        ppy = self.latest_intrinsics["ppy"]
        y = 96
        for name, point_base in points_base.items():
            point_camera = transform_point(T_camera_base, point_base)
            if point_camera[2] <= 0.0:
                label = f"{name}: behind camera"
            else:
                u = int(round(fx * point_camera[0] / point_camera[2] + ppx))
                v = int(round(fy * point_camera[1] / point_camera[2] + ppy))
                label = f"{name}: ({u},{v}) base=({point_base[0]:.3f},{point_base[1]:.3f},{point_base[2]:.3f})"
                if 0 <= u < display.shape[1] and 0 <= v < display.shape[0]:
                    cv2.circle(display, (u, v), 8, (255, 0, 255), 2)
                    cv2.putText(
                        display,
                        name.rsplit("_", 1)[-1],
                        (u + 8, v - 8),
                        cv2.FONT_HERSHEY_SIMPLEX,
                        0.5,
                        (255, 0, 255),
                        1,
                        cv2.LINE_AA,
                    )
            cv2.putText(display, label, (10, y), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (255, 0, 255), 1, cv2.LINE_AA)
            y += 18

    def run(self) -> None:
        while True:
            color, depth, intrinsics = self.read()
            self.latest_color = color
            self.latest_depth = depth
            self.latest_intrinsics = intrinsics

            detection = self.detector.detect(color, intrinsics)
            display = detection["debug_image"]
            self.draw_fk_projection(display)
            if self.last_point is not None:
                u, v, _depth_m, _point_camera, point_base = self.last_point
                cv2.circle(display, (int(u), int(v)), 7, (0, 0, 255), 2)
                cv2.putText(
                    display,
                    f"P_base=({point_base[0]:.3f},{point_base[1]:.3f},{point_base[2]:.3f})",
                    (10, 72),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.55,
                    (0, 0, 255),
                    1,
                    cv2.LINE_AA,
                )
            cv2.putText(
                display,
                "Click any pixel to print P_camera and P_base. [q] quit",
                (10, 24),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.55,
                (30, 255, 30),
                1,
                cv2.LINE_AA,
            )

            if detection["success"] and detection["charuco_corners"] is not None:
                center = detection["charuco_corners"].reshape(-1, 2).mean(axis=0)
                center_u, center_v = int(center[0]), int(center[1])
                cv2.circle(display, (center_u, center_v), 5, (0, 255, 255), -1)
                cv2.putText(
                    display,
                    "Press c to report ChArUco center",
                    (10, 48),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.55,
                    (30, 255, 30),
                    1,
                    cv2.LINE_AA,
                )
            cv2.imshow("Eye-to-hand validation", display)
            key = cv2.waitKey(1) & 0xFF
            if key in (ord("q"), 27):
                return
            if key == ord("c") and detection["success"] and detection["charuco_corners"] is not None:
                center = detection["charuco_corners"].reshape(-1, 2).mean(axis=0)
                self.report_pixel(int(center[0]), int(center[1]))


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Validate eye-to-hand calibration with live D435 frames.")
    parser.add_argument("--calibration", required=True)
    parser.add_argument("--camera", default="chest_d435")
    parser.add_argument("--serial", default=None, help="Optional RealSense serial. Use this for D415/D435 disambiguation.")
    parser.add_argument("--base-frame", default="openarm_body_link0")
    parser.add_argument("--arm", choices=["left", "right"], default="right")
    parser.add_argument("--urdf", default=None, help="Optional generated URDF file for projecting live-state FK into the camera image.")
    parser.add_argument("--live-state-file", default=None, help="Optional gravity-compensation live-state YAML for FK projection.")
    parser.add_argument(
        "--project-links",
        nargs="*",
        default=None,
        help="Robot links to project when --urdf and --live-state-file are provided.",
    )
    parser.add_argument(
        "--config",
        default=str(REPO_ROOT / "config" / "eye_to_hand_calibration.yaml"),
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    fk_projector = None
    if args.urdf and args.live_state_file:
        project_links = args.project_links
        if project_links is None:
            side = "right" if args.arm == "right" else "left"
            project_links = [f"openarm_{side}_hand", f"openarm_{side}_hand_tcp"]
        fk_projector = LiveStateFkProjector(
            urdf_path=Path(args.urdf),
            live_state_path=Path(args.live_state_file),
            arm=args.arm,
            base_frame=args.base_frame,
            target_links=project_links,
        )
    app = ValidationApp(
        calibration_path=Path(args.calibration),
        camera_name=args.camera,
        base_frame=args.base_frame,
        arm=args.arm,
        config_path=Path(args.config),
        serial=args.serial,
        fk_projector=fk_projector,
    )
    app.start()
    try:
        app.run()
    finally:
        app.stop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
