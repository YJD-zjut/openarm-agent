#!/usr/bin/env python3
from __future__ import annotations

import argparse
import faulthandler
import json
import os
import subprocess
import sys
import time
import traceback
from datetime import datetime, timezone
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
from rclpy.node import Node
from rclpy.qos import qos_profile_sensor_data
from sensor_msgs.msg import JointState
from scipy.spatial.transform import Rotation
from tf2_ros import Buffer, TransformException, TransformListener
from urdf_parser_py.urdf import URDF
import yaml

REPO_ROOT = Path(__file__).resolve().parents[1]
SRC_ROOT = REPO_ROOT / "src"
if str(SRC_ROOT) not in sys.path:
    sys.path.insert(0, str(SRC_ROOT))

from calibration.calibration_target_detector import ChArUcoTargetDetector
from calibration.transform_utils import matrix_to_dict, matrix_from_translation_quaternion
from calibration.sample_timing import validate_state_window


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def load_yaml(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    return yaml.safe_load(path.read_text(encoding="utf-8")) or {}


def save_yaml(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(yaml.safe_dump(payload, allow_unicode=True, sort_keys=False), encoding="utf-8")


def json_default(value: Any) -> str:
    if isinstance(value, datetime):
        return value.isoformat()
    raise TypeError(f"Object of type {value.__class__.__name__} is not JSON serializable")


def load_live_state_payload(path: Path) -> dict[str, Any] | None:
    try:
        with path.open(encoding="utf-8") as handle:
            payload = yaml.safe_load(handle) or {}
            stat = os.fstat(handle.fileno())
        payload['_snapshot'] = {
            'file_mtime_ns': stat.st_mtime_ns, 'file_mtime_s': stat.st_mtime_ns / 1e9,
            'host_read_time_s': time.time(), 'host_read_monotonic_s': time.monotonic(),
        }
    except (OSError, yaml.YAMLError, TypeError):
        return None
    joints = payload.get("joints_rad")
    if not isinstance(joints, dict):
        return None
    try:
        payload["joints_rad"] = {str(name): float(value) for name, value in joints.items()}
        if "gripper_rad" in payload:
            payload["gripper_rad"] = float(payload["gripper_rad"])
        if isinstance(payload.get("recorded_at"), datetime):
            payload["recorded_at"] = payload["recorded_at"].isoformat()
        return payload
    except Exception:
        return None


def load_live_state_file(path: Path) -> dict[str, float] | None:
    payload = load_live_state_payload(path)
    if payload is None:
        return None
    joints = payload.get("joints_rad")
    return joints if isinstance(joints, dict) else None


def normalize_live_state_joint_names(joints: dict[str, float], arm: str) -> dict[str, float]:
    prefix = "openarm_right_joint" if arm == "right" else "openarm_left_joint"
    normalized: dict[str, float] = {}
    for name, value in joints.items():
        if name.startswith("joint_"):
            suffix = name.split("_", 1)[1]
            normalized[f"{prefix}{suffix}"] = value
        normalized[name] = value
    return normalized


def log_line(log_path: Path | None, message: str) -> None:
    print(message, flush=True)
    if log_path is None:
        return
    log_path.parent.mkdir(parents=True, exist_ok=True)
    with log_path.open("a", encoding="utf-8") as handle:
        handle.write(message + "\n")


def default_session_config() -> dict[str, Any]:
    return {
        "camera": {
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
        "depth": {
            "align_depth_to_color": True,
            "depth_window_size": 7,
            "invalid_depth_policy": "median_or_fail",
        },
    }


def normalize_session_config(payload: dict[str, Any]) -> dict[str, Any]:
    config = default_session_config()
    for section in ("camera", "charuco", "depth"):
        config[section].update(payload.get(section, {}))
    return config


class TfPoseReader(Node):
    def __init__(self, base_frame: str, ee_frame: str):
        super().__init__("eye_to_hand_tf_reader")
        self.base_frame = base_frame
        self.ee_frame = ee_frame
        self.buffer = Buffer()
        self.listener = TransformListener(self.buffer, self)

    def lookup_transform_matrix(self) -> np.ndarray:
        transform = self.buffer.lookup_transform(
            self.base_frame,
            self.ee_frame,
            rclpy.time.Time(),
        )
        translation = transform.transform.translation
        rotation = transform.transform.rotation
        return matrix_from_translation_quaternion(
            [translation.x, translation.y, translation.z],
            [rotation.x, rotation.y, rotation.z, rotation.w],
        )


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
    axis_vec = axis_vec / norm
    matrix = np.eye(4, dtype=np.float64)
    matrix[:3, :3] = Rotation.from_rotvec(axis_vec * angle).as_matrix()
    return matrix


def matrix_from_axis_translation(axis: list[float], distance: float) -> np.ndarray:
    axis_vec = np.asarray(axis, dtype=np.float64)
    norm = np.linalg.norm(axis_vec)
    if norm < 1e-12:
        return np.eye(4, dtype=np.float64)
    axis_vec = axis_vec / norm
    matrix = np.eye(4, dtype=np.float64)
    matrix[:3, 3] = axis_vec * distance
    return matrix


class JointStateFkPoseReader(Node):
    def __init__(self, base_frame: str, ee_frame: str):
        super().__init__("eye_to_hand_fk_reader")
        self.base_frame = base_frame
        self.ee_frame = ee_frame
        self.latest_joint_state: JointState | None = None
        self.subscription = self.create_subscription(
            JointState,
            "/joint_states",
            self._on_joint_state,
            qos_profile_sensor_data,
        )
        self.robot = self._load_robot_model()
        self.chain = self._build_chain()

    def _on_joint_state(self, msg: JointState) -> None:
        self.latest_joint_state = msg

    def _load_robot_model(self) -> URDF:
        xacro_path = "/home/yjd/openarm_ws/src/openarm_description/urdf/robot/v10.urdf.xacro"
        urdf_xml = subprocess.check_output(["xacro", xacro_path, "bimanual:=true"], text=True)
        return URDF.from_xml_string(urdf_xml)

    def _build_chain(self) -> list[Any]:
        child_to_joint = {joint.child: joint for joint in self.robot.joints}
        chain: list[Any] = []
        current = self.ee_frame
        while current != self.base_frame:
            joint = child_to_joint.get(current)
            if joint is None:
                raise RuntimeError(
                    f"FK chain build failed: could not connect {self.base_frame} -> {self.ee_frame}"
                )
            chain.append(joint)
            current = joint.parent
        chain.reverse()
        return chain

    def lookup_transform_matrix(self, force_cli: bool = False) -> np.ndarray:
        joint_positions = self._get_joint_positions(force_cli=force_cli)
        return self.transform_from_joint_positions(joint_positions)

    def transform_from_joint_positions(self, joint_positions: dict[str, float]) -> np.ndarray:
        transform = np.eye(4, dtype=np.float64)
        for joint in self.chain:
            origin_xyz = (
                list(joint.origin.xyz)
                if joint.origin is not None and joint.origin.xyz is not None
                else [0.0, 0.0, 0.0]
            )
            origin_rpy = (
                list(joint.origin.rpy)
                if joint.origin is not None and joint.origin.rpy is not None
                else [0.0, 0.0, 0.0]
            )
            transform = transform @ matrix_from_xyz_rpy(origin_xyz, origin_rpy)

            if joint.joint_type in ("revolute", "continuous"):
                angle = float(joint_positions.get(joint.name, 0.0))
                axis = list(joint.axis) if joint.axis is not None else [0.0, 0.0, 1.0]
                transform = transform @ matrix_from_axis_angle(axis, angle)
            elif joint.joint_type == "prismatic":
                distance = float(joint_positions.get(joint.name, 0.0))
                axis = list(joint.axis) if joint.axis is not None else [0.0, 0.0, 1.0]
                transform = transform @ matrix_from_axis_translation(axis, distance)

        return transform

    def _get_joint_positions(self, force_cli: bool = False) -> dict[str, float]:
        if not force_cli and self.latest_joint_state is not None:
            return {
                name: position
                for name, position in zip(self.latest_joint_state.name, self.latest_joint_state.position)
            }
        cli_msg = self._read_joint_state_via_cli()
        return {
            name: position
            for name, position in zip(cli_msg["name"], cli_msg["position"])
        }

    def _read_joint_state_via_cli(self) -> dict[str, Any]:
        output = subprocess.check_output(
            ["timeout", "3", "ros2", "topic", "echo", "/joint_states", "--once"],
            text=True,
        )
        docs = [doc for doc in yaml.safe_load_all(output) if doc]
        if not docs:
            raise RuntimeError("No /joint_states payload received from ros2 topic echo.")
        payload = docs[0]
        if "name" not in payload or "position" not in payload:
            raise RuntimeError("Malformed /joint_states payload from ros2 topic echo.")
        return payload


class RealSenseCapture:
    def __init__(self, width: int, height: int, fps: int, serial: str | None = None):
        self.pipeline = rs.pipeline()
        self.config = rs.config()
        self.serial = serial
        if serial:
            self.config.enable_device(serial)
        self.config.enable_stream(rs.stream.color, width, height, rs.format.bgr8, fps)
        self.config.enable_stream(rs.stream.depth, width, height, rs.format.z16, fps)
        self.profile = None
        self.align = rs.align(rs.stream.color)
        self.depth_scale = None
        self.camera_frame = None
        self.last_frame_timing: dict[str, Any] = {}

    def start(self) -> None:
        self.profile = self.pipeline.start(self.config)
        depth_sensor = self.profile.get_device().first_depth_sensor()
        self.depth_scale = float(depth_sensor.get_depth_scale())

    def read(self) -> tuple[np.ndarray, np.ndarray, dict[str, Any], float]:
        frames = self.pipeline.wait_for_frames(3000)
        received_at = time.time()
        received_monotonic = time.monotonic()
        aligned_frames = self.align.process(frames)
        color_frame = aligned_frames.get_color_frame()
        depth_frame = aligned_frames.get_depth_frame()
        if not color_frame or not depth_frame:
            raise RuntimeError("Failed to read aligned color/depth frame from RealSense")
        self.last_frame_timing = {
            'color_timestamp_s': color_frame.get_timestamp() / 1000.0,
            'depth_timestamp_s': depth_frame.get_timestamp() / 1000.0,
            'color_timestamp_domain': str(color_frame.get_frame_timestamp_domain()),
            'depth_timestamp_domain': str(depth_frame.get_frame_timestamp_domain()),
            'color_frame_number': color_frame.get_frame_number(),
            'depth_frame_number': depth_frame.get_frame_number(),
            'host_receive_time_s': received_at, 'host_receive_monotonic_s': received_monotonic,
        }

        color = np.asanyarray(color_frame.get_data())
        depth = np.asanyarray(depth_frame.get_data())
        intrinsics = color_frame.profile.as_video_stream_profile().intrinsics
        payload = {
            "camera_matrix": [
                [intrinsics.fx, 0.0, intrinsics.ppx],
                [0.0, intrinsics.fy, intrinsics.ppy],
                [0.0, 0.0, 1.0],
            ],
            "dist_coeffs": list(intrinsics.coeffs),
            "width": intrinsics.width,
            "height": intrinsics.height,
            "fx": intrinsics.fx,
            "fy": intrinsics.fy,
            "ppx": intrinsics.ppx,
            "ppy": intrinsics.ppy,
        }
        return color, depth, payload, color_frame.get_timestamp() / 1000.0

    def stop(self) -> None:
        self.pipeline.stop()


class EyeToHandCollector:
    def __init__(self, args: argparse.Namespace, session_cfg: dict[str, Any]):
        self.args = args
        self.session_dir = Path(args.output).resolve()
        self.images_dir = self.session_dir / "images"
        self.depth_dir = self.session_dir / "depth"
        self.samples_path = self.session_dir / "samples.jsonl"
        self.metadata_path = self.session_dir / "metadata.yaml"
        self.session_cfg = session_cfg
        self.capture = RealSenseCapture(
            width=int(session_cfg["camera"]["width"]),
            height=int(session_cfg["camera"]["height"]),
            fps=int(session_cfg["camera"]["fps"]),
            serial=args.serial,
        )
        self.detector = ChArUcoTargetDetector(
            squares_x=int(session_cfg["charuco"]["squares_x"]),
            squares_y=int(session_cfg["charuco"]["squares_y"]),
            square_length=float(session_cfg["charuco"]["square_length_m"]),
            marker_length=float(session_cfg["charuco"]["marker_length_m"]),
            dictionary_name=session_cfg["charuco"]["dictionary"],
        )
        self.samples: list[dict[str, Any]] = []
        self.latest_color: np.ndarray | None = None
        self.latest_depth: np.ndarray | None = None
        self.latest_intrinsics: dict[str, Any] | None = None
        self.latest_timestamp: float | None = None
        self.latest_detection: dict[str, Any] | None = None
        self.latest_tf_matrix: np.ndarray | None = None
        self.pose_reader: JointStateFkPoseReader | None = None
        self.tf_reader: TfPoseReader | None = None
        self.frame_index = 0
        self.display_fps = 0.0
        self._fps_last_time = time.monotonic()
        self._fps_last_frame_index = 0
        self._detect_every_n_frames = 3
        self._pose_check_every_n_frames = 15
        self.pose_source_ok = False
        self.live_state_file = Path(
            "/tmp/openarm_right_arm_live_state.yaml" if args.arm == "right" else "/tmp/openarm_left_arm_live_state.yaml"
        )
        self.use_live_state = not bool(getattr(args, "disable_live_state", False))
        self.save_state_window: list[dict[str, Any]] = []

    def setup_directories(self) -> None:
        self.images_dir.mkdir(parents=True, exist_ok=True)
        self.depth_dir.mkdir(parents=True, exist_ok=True)
        if self.samples_path.exists():
            self.samples = [
                json.loads(line)
                for line in self.samples_path.read_text(encoding="utf-8").splitlines()
                if line.strip()
            ]
        else:
            self.samples_path.touch()
        metadata = load_yaml(self.metadata_path)
        if not metadata:
            metadata = {
                "session": {
                    "type": self.args.calibration_type,
                    "camera_name": self.args.camera,
                    "camera_serial": self.args.serial,
                    "camera_frame": self.session_cfg["camera"]["camera_frame"],
                    "base_frame": self.args.base_frame,
                    "ee_frame": self.args.ee_frame,
                    "target_type": self.args.target,
                    "created_at": utc_now_iso(),
                    "num_samples": self.args.num_samples,
                    "collected_samples": len(self.samples),
                },
                "charuco": self.session_cfg["charuco"],
                "collection": {
                    "mode": "manual_key_capture",
                    "gravity_compensation_used": True,
                    "note": (
                        "Robot was manually moved under gravity compensation. "
                        "Samples were saved only after the robot became static."
                    ),
                },
                "camera_intrinsics": {},
                "depth": self.session_cfg["depth"],
                "runtime": {
                    "use_depth_for_xyz": True,
                    "fallback_to_table_height": False,
                },
            }
            save_yaml(self.metadata_path, metadata)
        else:
            metadata.setdefault("session", {})
            metadata["session"]["collected_samples"] = len(self.samples)
            save_yaml(self.metadata_path, metadata)

    def update_metadata(self) -> None:
        metadata = load_yaml(self.metadata_path)
        metadata.setdefault("session", {})
        metadata["session"]["collected_samples"] = len(self.samples)
        if self.latest_intrinsics is not None:
            metadata["camera_intrinsics"] = self.latest_intrinsics
        save_yaml(self.metadata_path, metadata)

    def _read_fresh_pose_matrix(self) -> np.ndarray:
        live_state_payload = load_live_state_payload(self.live_state_file) if self.use_live_state else None
        live_state = (
            live_state_payload.get("joints_rad")
            if live_state_payload is not None and isinstance(live_state_payload.get("joints_rad"), dict)
            else None
        )
        live_state_error: Exception | None = None
        if live_state is not None and self.pose_reader is not None:
            try:
                pose = self.pose_reader.transform_from_joint_positions(
                    normalize_live_state_joint_names(live_state, self.args.arm)
                )
                self.latest_tf_matrix = pose
                return pose
            except Exception as exc:
                live_state_error = exc
        tf_error: Exception | None = None
        fk_error: Exception | None = None
        if self.tf_reader is not None:
            try:
                pose = self.tf_reader.lookup_transform_matrix()
                self.latest_tf_matrix = pose
                return pose
            except Exception as exc:
                tf_error = exc
        if self.pose_reader is not None:
            try:
                pose = self.pose_reader.lookup_transform_matrix(force_cli=True)
                self.latest_tf_matrix = pose
                return pose
            except Exception as exc:
                fk_error = exc
        details = []
        if live_state_error is not None:
            details.append(f"LIVE_STATE={live_state_error}")
        if tf_error is not None:
            details.append(f"TF={tf_error}")
        if fk_error is not None:
            details.append(f"FK={fk_error}")
        message = "; ".join(details) if details else "pose source unavailable"
        raise RuntimeError(message)

    def save_sample(self) -> None:
        if not self._settle_before_save():
            return
        try:
            for _ in range(3):
                if self.use_live_state:
                    state = load_live_state_payload(self.live_state_file)
                    if state is None:
                        raise ValueError('Gravity-comp joint snapshot unavailable during capture')
                    self.save_state_window.append(state)
                self.latest_color, self.latest_depth, self.latest_intrinsics, self.latest_timestamp = self.capture.read()
            self.latest_detection = self.detector.detect(self.latest_color, self.latest_intrinsics)
        except Exception as exc:
            print(f"Cannot save sample: fresh frame capture failed ({exc}).")
            return
        if self.latest_color is None or self.latest_depth is None or self.latest_intrinsics is None:
            print("No frame available yet.")
            return
        if self.latest_detection is None or not self.latest_detection["success"]:
            print("Cannot save sample: ChArUco detection failed.")
            return
        live_state_payload = None
        sample_timing = {'frame': dict(self.capture.last_frame_timing),
                         'association': 'ROS fallback; exact pairing not verified'}
        try:
            if self.use_live_state:
                for index in range(2):
                    state = load_live_state_payload(self.live_state_file)
                    if state is None:
                        raise ValueError('Gravity-comp joint snapshot unavailable')
                    self.save_state_window.append(state)
                    if index == 0:
                        time.sleep(0.12)
                check = self._validate_save_state_window()
                received = self.capture.last_frame_timing['host_receive_time_s']
                live_state_payload = min(self.save_state_window,
                    key=lambda state: abs(state['_snapshot']['file_mtime_s'] - received))
                pose_matrix = self.pose_reader.transform_from_joint_positions(
                    normalize_live_state_joint_names(live_state_payload['joints_rad'], self.args.arm))
                sample_timing.update({'association': 'nearest host write to frame receipt; static bracket verified',
                    'static_guard': check, 'state_snapshots': self.save_state_window,
                    'selected_state_snapshot': live_state_payload['_snapshot'],
                    'exact_exposure_state_sync_verified': False})
            else:
                pose_matrix = self._read_fresh_pose_matrix()
        except Exception as exc:
            print(f"Cannot save sample: pose/timing check failed ({exc}).")
            return

        sample_id = len(self.samples) + 1
        rgb_name = f"rgb_{sample_id:06d}.png"
        depth_name = f"depth_{sample_id:06d}.npy"
        cv2.imwrite(str(self.images_dir / rgb_name), self.latest_color)
        np.save(self.depth_dir / depth_name, self.latest_depth)

        sample = {
            "sample_id": sample_id,
            "timestamp": float(self.latest_timestamp),
            "sample_timing": sample_timing,
            "rgb_path": f"images/{rgb_name}",
            "depth_path": f"depth/{depth_name}",
            "base_frame": self.args.base_frame,
            "ee_frame": self.args.ee_frame,
            "target_type": self.args.target,
            "T_base_ee": matrix_to_dict(pose_matrix),
            "T_camera_target": matrix_to_dict(self.latest_detection["T_camera_target"]),
            "pose_source": {
                "type": "gravity_comp_live_state" if live_state_payload is not None else "tf_or_joint_state_fallback",
                "live_state_file": str(self.live_state_file) if live_state_payload is not None else None,
                "live_state_recorded_at": live_state_payload.get("recorded_at") if live_state_payload else None,
                "live_state_joints_rad": live_state_payload.get("joints_rad") if live_state_payload else None,
                "live_state_gripper_rad": live_state_payload.get("gripper_rad") if live_state_payload else None,
                "live_state_has_gripper": live_state_payload.get("has_gripper") if live_state_payload else None,
            },
            "charuco": {
                "detected": True,
                "num_corners": int(self.latest_detection["num_corners"]),
                "num_markers": int(self.latest_detection["num_markers"]),
                "reprojection_error_px": None,
            },
        }
        self.samples.append(sample)
        with self.samples_path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(sample, ensure_ascii=False, default=json_default) + "\n")
        self.update_metadata()
        print(f"Saved sample {sample_id} -> {self.session_dir}")

    def _settle_before_save(self) -> bool:
        settle_sec = max(0.0, float(self.args.save_settle_sec))
        self.save_state_window = []
        if not self.use_live_state:
            time.sleep(settle_sec)
            return True
        deadline = time.monotonic() + max(settle_sec, 0.15)
        try:
            while True:
                state = load_live_state_payload(self.live_state_file)
                if state is None:
                    raise ValueError('Gravity-comp joint snapshot unavailable')
                self.save_state_window.append(state)
                if time.monotonic() >= deadline:
                    break
                time.sleep(0.03)
            self._validate_save_state_window()
        except ValueError as exc:
            print(f"Cannot save sample: {exc}.")
            return False
        return True

    def _validate_save_state_window(self) -> dict[str, Any]:
        prefix = 'openarm_right_joint' if self.args.arm == 'right' else 'openarm_left_joint'
        states = [dict(state, joints_rad=normalize_live_state_joint_names(state['joints_rad'], self.args.arm))
                  for state in self.save_state_window]
        return validate_state_window(states, [f'{prefix}{i}' for i in range(1, 8)],
            max_age_s=float(getattr(self.args, 'max_state_age_sec', 0.3)),
            max_drift_rad=np.deg2rad(float(self.args.max_save_joint_drift_deg)))

    def undo_last_sample(self) -> None:
        if not self.samples:
            print("No samples to undo.")
            return
        sample = self.samples.pop()
        for key in ("rgb_path", "depth_path"):
            relative = sample.get(key)
            if not relative:
                continue
            path = self.session_dir / relative
            if path.exists():
                path.unlink()
        self.samples_path.write_text(
            "".join(json.dumps(item, ensure_ascii=False, default=json_default) + "\n" for item in self.samples),
            encoding="utf-8",
        )
        self.update_metadata()
        print(f"Removed sample {sample['sample_id']}")

    def render_overlay(self, image: np.ndarray, tf_ok: bool) -> np.ndarray:
        overlay_lines = [
            f"{self.args.calibration_type} calibration collection",
            f"Session: {self.session_dir.name}",
            f"Camera: {self.args.camera}",
            f"Base frame: {self.args.base_frame}",
            f"EE frame: {self.args.ee_frame}",
            f"Samples: {len(self.samples)} / {self.args.num_samples}",
            f"ChArUco: {'detected' if self.latest_detection and self.latest_detection['success'] else 'not detected'}",
            f"Pose source: {'TF/FK OK' if tf_ok else 'FAIL'}",
            f"Display FPS: {self.display_fps:.1f}",
            f"Frame: {self.frame_index}",
            f"Save path: {self.session_dir}",
            "Press [s/Space] save, [r] undo, [q] quit, [h] help",
        ]
        output = image.copy()
        y = 24
        for line in overlay_lines:
            cv2.putText(output, line, (10, y), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (30, 255, 30), 1, cv2.LINE_AA)
            y += 22
        return output


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Collect RealSense ChArUco calibration samples.")
    parser.add_argument("--calibration-type", choices=["eye_to_hand", "eye_in_hand"], default="eye_to_hand")
    parser.add_argument("--camera", default="chest_d435")
    parser.add_argument("--serial", default=None, help="Optional RealSense serial. Use this for D415/D435 disambiguation.")
    parser.add_argument("--arm", choices=["left", "right"], default="right")
    parser.add_argument("--base-frame", default="openarm_body_link0")
    parser.add_argument("--ee-frame", default="openarm_right_hand")
    parser.add_argument("--target", default="charuco")
    parser.add_argument("--output", required=True)
    parser.add_argument("--num-samples", type=int, default=30)
    parser.add_argument(
        "--config",
        default=str(REPO_ROOT / "config" / "eye_to_hand_calibration.yaml"),
    )
    parser.add_argument(
        "--log-file",
        default="/tmp/eye_to_hand_collect.log",
    )
    parser.add_argument(
        "--save-settle-sec",
        type=float,
        default=0.0,
        help="Wait this long after pressing save, then capture a fresh frame and pose.",
    )
    parser.add_argument(
        "--max-save-joint-drift-deg",
        type=float,
        default=0.2,
        help="Reject save if live-state joints vary more than this across settling and capture.",
    )
    parser.add_argument(
        "--disable-live-state",
        action="store_true",
        help="Do not read /tmp gravity-comp live-state; use TF/FK from ROS /joint_states instead.",
    )
    parser.add_argument('--max-state-age-sec', type=float, default=0.3,
                        help='Reject gravity-comp samples when the host state file is older than this.')
    return parser.parse_args()


def print_help() -> None:
    print("Keyboard controls:")
    print("  s / Space  Save current sample")
    print("  r          Undo last sample")
    print("  q / Esc    Quit collection")
    print("  h          Print this help")
    print("Save is allowed only when ChArUco is detected and pose lookup succeeds.")


def ensure_output_directory(output_dir: Path) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)
    probe_path = output_dir / ".write_probe"
    probe_path.write_text("ok", encoding="utf-8")
    probe_path.unlink()


def run_startup_preflight(
    collector: EyeToHandCollector,
    tf_reader: TfPoseReader,
    fk_reader: JointStateFkPoseReader,
    args: argparse.Namespace,
    log_path: Path | None,
) -> None:
    log_line(log_path, "=== Eye-to-hand Startup Check ===")
    log_line(log_path, f"Camera name : {args.camera}")
    log_line(log_path, f"Camera serial: {args.serial or '(auto)'}")
    log_line(log_path, f"Base frame  : {args.base_frame}")
    log_line(log_path, f"EE frame    : {args.ee_frame}")
    log_line(log_path, f"Output dir  : {collector.session_dir}")

    try:
        ensure_output_directory(collector.session_dir)
        log_line(log_path, "[OK] Output directory is writable.")
    except Exception as exc:
        raise RuntimeError(f"Output directory is not writable: {collector.session_dir}") from exc

    try:
        log_line(log_path, "[STEP] Starting D435 pipeline...")
        collector.capture.start()
        log_line(log_path, "[OK] D435 pipeline started.")
    except Exception as exc:
        raise RuntimeError(
            "Failed to start D435. Check USB connection, permissions, and whether another program is using the camera."
        ) from exc

    try:
        log_line(log_path, "[STEP] Reading first aligned color/depth frames...")
        color = depth = intrinsics = timestamp = None
        for _ in range(10):
            color, depth, intrinsics, timestamp = collector.capture.read()
        assert color is not None and depth is not None and intrinsics is not None and timestamp is not None
        collector.latest_color = color
        collector.latest_depth = depth
        collector.latest_intrinsics = intrinsics
        collector.latest_timestamp = timestamp
        log_line(
            log_path,
            "[OK] D435 frame received: "
            f"{intrinsics['width']}x{intrinsics['height']} @ {collector.session_cfg['camera']['fps']}fps"
        )
    except Exception as exc:
        raise RuntimeError("D435 started but no valid aligned color/depth frame was received.") from exc

    tf_error: Exception | None = None
    fk_error: Exception | None = None
    log_line(log_path, "[STEP] Checking pose source...")
    live_state = load_live_state_file(collector.live_state_file) if collector.use_live_state else None
    if live_state is not None:
        try:
            collector.latest_tf_matrix = fk_reader.transform_from_joint_positions(
                normalize_live_state_joint_names(live_state, args.arm)
            )
            collector.pose_source_ok = True
            log_line(
                log_path,
                f"[OK] Live state file available: {collector.live_state_file}",
            )
            log_line(log_path, "=== Startup Check Passed ===")
            collector.update_metadata()
            return
        except Exception as exc:
            log_line(
                log_path,
                f"[WARN] Live state pose fallback failed. Continuing with TF/FK checks... ({exc})",
            )
    log_line(log_path, "[STEP] Checking TF...")
    for _ in range(120):
        rclpy.spin_once(tf_reader, timeout_sec=0.01)
        rclpy.spin_once(fk_reader, timeout_sec=0.01)
        try:
            collector.latest_tf_matrix = tf_reader.lookup_transform_matrix()
            tf_error = None
            break
        except TransformException as exc:
            tf_error = exc
    if tf_error is not None:
        log_line(
            log_path,
            f"[WARN] TF lookup failed for {args.base_frame} -> {args.ee_frame}. Trying FK fallback from /joint_states...",
        )
        for _ in range(500):
            rclpy.spin_once(fk_reader, timeout_sec=0.01)
            try:
                collector.latest_tf_matrix = fk_reader.lookup_transform_matrix()
                fk_error = None
                break
            except Exception as exc:
                fk_error = exc
        if fk_error is not None:
            raise RuntimeError(
                f"Both TF and FK fallback failed for {args.base_frame} -> {args.ee_frame}. "
                "Check that openarm_bringup is running and /joint_states is healthy."
            ) from fk_error
        log_line(log_path, f"[OK] FK fallback available: {args.base_frame} -> {args.ee_frame}")
    else:
        log_line(log_path, f"[OK] TF available: {args.base_frame} -> {args.ee_frame}")
    collector.pose_source_ok = True

    log_line(log_path, "[STEP] Running initial ChArUco detection...")
    detection = collector.detector.detect(collector.latest_color, collector.latest_intrinsics)
    collector.latest_detection = detection
    if detection["success"]:
        log_line(
            log_path,
            f"[OK] ChArUco currently visible ({detection['num_corners']} corners, {detection['num_markers']} markers)."
        )
    else:
        log_line(
            log_path,
            "[WARN] ChArUco not visible yet. This is not fatal, but you will not be able to save samples until the board enters view."
        )

    collector.update_metadata()
    log_line(log_path, "=== Startup Check Passed ===")


def main() -> int:
    args = parse_args()
    log_path = Path(args.log_file).resolve() if args.log_file else None
    if log_path is not None:
        log_path.parent.mkdir(parents=True, exist_ok=True)
        log_path.write_text("", encoding="utf-8")
        faulthandler_log = log_path.open("a", encoding="utf-8")
        faulthandler.enable(faulthandler_log, all_threads=True)
        log_line(log_path, f"[INFO] Logging startup details to {log_path}")
    config = load_yaml(Path(args.config))
    session_cfg = normalize_session_config(config)

    log_line(log_path, "[STEP] Initializing rclpy...")
    rclpy.init()
    log_line(log_path, "[STEP] Creating TF reader...")
    tf_reader = TfPoseReader(args.base_frame, args.ee_frame)
    log_line(log_path, "[STEP] Creating FK reader...")
    fk_reader = JointStateFkPoseReader(args.base_frame, args.ee_frame)
    log_line(log_path, "[STEP] Creating collector...")
    collector = EyeToHandCollector(args, session_cfg)
    collector.tf_reader = tf_reader
    collector.pose_reader = fk_reader
    log_line(log_path, "[STEP] Preparing output directories...")
    collector.setup_directories()
    try:
        run_startup_preflight(collector, tf_reader, fk_reader, args, log_path)
    except Exception as exc:
        log_line(log_path, f"[ERROR] Startup check failed: {exc}")
        traceback.print_exc()
        try:
            collector.capture.stop()
        except Exception:
            pass
        tf_reader.destroy_node()
        fk_reader.destroy_node()
        rclpy.shutdown()
        return 1

    print_help()

    try:
        while rclpy.ok():
            collector.frame_index += 1
            rclpy.spin_once(tf_reader, timeout_sec=0.01)
            rclpy.spin_once(fk_reader, timeout_sec=0.01)
            color, depth, intrinsics, timestamp = collector.capture.read()
            collector.latest_color = color
            collector.latest_depth = depth
            collector.latest_intrinsics = intrinsics
            collector.latest_timestamp = timestamp

            if collector.latest_detection is None or collector.frame_index % collector._detect_every_n_frames == 0:
                detection = collector.detector.detect(color, intrinsics)
                collector.latest_detection = detection
            else:
                detection = dict(collector.latest_detection)
                detection["debug_image"] = color.copy()

            if collector.frame_index % collector._pose_check_every_n_frames == 0 or collector.frame_index == 1:
                tf_ok = True
                live_state = load_live_state_file(collector.live_state_file) if collector.use_live_state else None
                if live_state is not None:
                    try:
                        collector.latest_tf_matrix = fk_reader.transform_from_joint_positions(
                            normalize_live_state_joint_names(live_state, args.arm)
                        )
                    except Exception:
                        collector.latest_tf_matrix = None
                        tf_ok = False
                else:
                    try:
                        collector.latest_tf_matrix = tf_reader.lookup_transform_matrix()
                    except TransformException:
                        try:
                            collector.latest_tf_matrix = fk_reader.lookup_transform_matrix()
                        except Exception:
                            collector.latest_tf_matrix = None
                            tf_ok = False
                collector.pose_source_ok = tf_ok
            else:
                tf_ok = collector.pose_source_ok

            if collector.metadata_path.exists() and not load_yaml(collector.metadata_path).get("camera_intrinsics"):
                collector.update_metadata()

            now = time.monotonic()
            elapsed = now - collector._fps_last_time
            if elapsed >= 0.5:
                collector.display_fps = (collector.frame_index - collector._fps_last_frame_index) / elapsed
                collector._fps_last_time = now
                collector._fps_last_frame_index = collector.frame_index

            display = collector.render_overlay(detection["debug_image"], tf_ok)
            cv2.imshow("Eye-to-hand calibration", display)
            key = cv2.waitKey(1) & 0xFF

            if key in (ord("q"), 27):
                break
            if key in (ord("h"),):
                print_help()
                continue
            if key in (ord("s"), 32):
                collector.save_sample()
                if len(collector.samples) >= args.num_samples:
                    print(f"Collected {len(collector.samples)} samples. Target reached.")
                continue
            if key == ord("r"):
                collector.undo_last_sample()
                continue
    finally:
        collector.capture.stop()
        try:
            cv2.destroyAllWindows()
        except Exception:
            pass
        tf_reader.destroy_node()
        fk_reader.destroy_node()
        rclpy.shutdown()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
