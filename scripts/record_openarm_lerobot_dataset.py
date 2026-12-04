#!/usr/bin/env python3
"""Record ROS-observed OpenArm demonstrations using LeRobotDataset v0.5 APIs."""

from __future__ import annotations

import argparse
import json
import socket
import time
from pathlib import Path

import cv2
import numpy as np
import pyrealsense2 as rs
from lerobot.datasets.lerobot_dataset import LeRobotDataset
from scipy.spatial.transform import Rotation
import yaml


REPO_ROOT = Path(__file__).resolve().parents[1]


class StateClient:
    def __init__(self, host: str, port: int) -> None:
        self.socket = socket.create_connection((host, port), timeout=3.0)
        self.socket.settimeout(1.0)
        self.reader = self.socket.makefile("r", encoding="utf-8")
        self.writer = self.socket.makefile("w", encoding="utf-8")

    def get(self) -> dict:
        self.writer.write("GET\n")
        self.writer.flush()
        response = json.loads(self.reader.readline())
        if not response.get("ok"):
            raise RuntimeError(response.get("error", "ROS state unavailable"))
        return response["state"]

    def close(self) -> None:
        self.reader.close()
        self.writer.close()
        self.socket.close()


class WristCamera:
    def __init__(self, serial: str, width: int, height: int, fps: int) -> None:
        self.pipeline = rs.pipeline()
        config = rs.config()
        config.enable_device(serial)
        config.enable_stream(rs.stream.color, width, height, rs.format.bgr8, fps)
        self.pipeline.start(config)

    def read_rgb(self) -> np.ndarray:
        frames = self.pipeline.wait_for_frames(1000)
        color = frames.get_color_frame()
        if not color:
            raise RuntimeError("No right-wrist RGB frame")
        return cv2.cvtColor(np.asanyarray(color.get_data()), cv2.COLOR_BGR2RGB)

    def close(self) -> None:
        self.pipeline.stop()


def state_feature_names() -> list[str]:
    names = [f"leader_joint_{i}_rad" for i in range(1, 8)]
    names += [f"task_joint_{i}_rad" for i in range(1, 8)]
    names += ["leader_gripper_position", "task_gripper_position"]
    names += [f"leader_tcp_{axis}" for axis in ("x_m", "y_m", "z_m", "rx_rad", "ry_rad", "rz_rad")]
    names += [f"task_tcp_{axis}" for axis in ("x_m", "y_m", "z_m", "rx_rad", "ry_rad", "rz_rad")]
    names += ["goal_cell_x", "goal_cell_y", "goal_cell_z"]
    names += [f"attachment_direction_{direction}" for direction in ("+x", "-x", "+y", "-y", "+z", "-z")]
    names += ["target_context_size"]
    return names


def transform_to_pose6(transform: list[list[float]]) -> np.ndarray:
    matrix = np.asarray(transform, dtype=np.float64)
    return np.concatenate(
        [matrix[:3, 3], Rotation.from_matrix(matrix[:3, :3]).as_rotvec()]
    )


def build_state_vector(state: dict, cell: tuple[int, int, int], direction: str, context: int) -> np.ndarray:
    encoded_direction = [float(direction == key) for key in ("+x", "-x", "+y", "-y", "+z", "-z")]
    vector = (
        list(state["left_joint_position_rad"])
        + list(state["right_joint_position_rad"])
        + [state["left_gripper_position"], state["right_gripper_position"]]
        + transform_to_pose6(state["left_tcp_base_matrix"]).tolist()
        + transform_to_pose6(state["right_tcp_base_matrix"]).tolist()
        + list(cell)
        + encoded_direction
        + [float(context)]
    )
    return np.asarray(vector, dtype=np.float32)


def parse_cell(value: str) -> tuple[int, int, int]:
    try:
        parts = tuple(int(part.strip()) for part in value.split(","))
    except ValueError as exc:
        raise argparse.ArgumentTypeError("cell must be x,y,z integers") from exc
    if len(parts) != 3:
        raise argparse.ArgumentTypeError("cell must be x,y,z integers")
    return parts


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo-id", required=True, help="Local dataset identifier, e.g. local/openarm_attach_v1")
    parser.add_argument("--output", type=Path, default=REPO_ROOT / "datasets" / "lerobot_openarm_attach")
    parser.add_argument("--camera-config", type=Path, default=REPO_ROOT / "config" / "cameras.yaml")
    parser.add_argument("--camera-serial", default=None)
    parser.add_argument("--camera-width", type=int, default=640)
    parser.add_argument("--camera-height", type=int, default=480)
    parser.add_argument("--camera-fps", type=int, default=30)
    parser.add_argument("--fps", type=int, default=15)
    parser.add_argument("--bridge-host", default="127.0.0.1")
    parser.add_argument("--bridge-port", type=int, default=8765)
    parser.add_argument("--target-cell", type=parse_cell, required=True)
    parser.add_argument("--direction", choices=["+x", "-x", "+y", "-y", "+z", "-z"], required=True)
    parser.add_argument("--context-size", type=int, required=True)
    parser.add_argument("--task", default="local magnetic cube attachment")
    return parser.parse_args()


def make_dataset(args: argparse.Namespace) -> LeRobotDataset:
    image_shape = (args.camera_height, args.camera_width, 3)
    features = {
        "observation.state": {
            "dtype": "float32",
            "shape": (len(state_feature_names()),),
            "names": state_feature_names(),
        },
        "observation.images.right_wrist": {
            "dtype": "video",
            "shape": image_shape,
            "names": ["height", "width", "channels"],
        },
        "action": {
            "dtype": "float32",
            "shape": (6,),
            "names": ["dx_m", "dy_m", "dz_m", "d_rx_rad", "d_ry_rad", "d_rz_rad"],
        },
    }
    return LeRobotDataset.create(
        repo_id=args.repo_id,
        root=args.output,
        fps=args.fps,
        robot_type="openarm_ros2_readonly_bridge",
        features=features,
        use_videos=True,
        streaming_encoding=False,
    )


def main() -> int:
    args = parse_args()
    if args.fps <= 0 or args.context_size < 1:
        raise SystemExit("fps must be positive and context-size must be at least 1")
    camera_cfg = yaml.safe_load(args.camera_config.read_text(encoding="utf-8"))
    serial = args.camera_serial or str(camera_cfg["cameras"]["right_wrist"]["serial"])
    dataset = None
    camera = None
    state_client = None
    window_created = False
    active = False
    previous_right_tcp = None
    last_sample_time = 0.0
    period = 1.0 / args.fps
    saved = 0
    try:
        camera = WristCamera(serial, args.camera_width, args.camera_height, args.camera_fps)
        state_client = StateClient(args.bridge_host, args.bridge_port)
        dataset = make_dataset(args)
        window = "LeRobot OpenArm ATTACH Recorder (record-only)"
        cv2.namedWindow(window, cv2.WINDOW_NORMAL)
        window_created = True
        print(
            f"LeRobot v0.5 dataset root: {dataset.root}\n"
            f"right wrist camera serial={serial}; bridge={args.bridge_host}:{args.bridge_port}\n"
            "s start successful episode | e save | x discard failed episode | q quit\n"
            "No robot command is sent; action labels are measured right TCP deltas.",
            flush=True,
        )
        while True:
            rgb = camera.read_rgb()
            try:
                state = state_client.get()
            except Exception as exc:
                state = None
                bridge_error = str(exc)
            else:
                bridge_error = ""

            display = cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR)
            status = "RECORDING" if active else "IDLE"
            cv2.putText(display, f"{status} | episodes saved: {saved}", (12, 28),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 0, 255) if active else (0, 220, 0), 2)
            cv2.putText(display, "s start | e save success | x discard | q quit", (12, 56),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.52, (0, 220, 0), 2)
            if state is None:
                cv2.putText(display, f"ROS state unavailable: {bridge_error[:70]}", (12, 84),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.48, (0, 0, 255), 2)
            cv2.imshow(window, display)
            key = cv2.waitKey(1) & 0xFF

            if key in (ord("q"), 27):
                if active:
                    dataset.clear_episode_buffer()
                break
            if key == ord("s") and not active:
                if state is None:
                    print("Cannot start: ROS joint state is unavailable", flush=True)
                else:
                    active = True
                    previous_right_tcp = None
                    last_sample_time = 0.0
                    print("Episode recording started", flush=True)
            elif key == ord("e") and active:
                dataset.save_episode()
                active = False
                saved += 1
                print(f"LeRobot episode saved ({saved})", flush=True)
            elif key == ord("x") and active:
                dataset.clear_episode_buffer()
                active = False
                previous_right_tcp = None
                print("Failed episode discarded", flush=True)

            now = time.monotonic()
            if active and state is None:
                dataset.clear_episode_buffer()
                active = False
                previous_right_tcp = None
                print("ROS state lost: discarded current episode", flush=True)
            elif active and now - last_sample_time >= period:
                right_tcp = np.asarray(state["right_tcp_base_matrix"], dtype=np.float64)
                action = (
                    np.zeros(6, dtype=np.float32)
                    if previous_right_tcp is None
                    else np.concatenate(
                        [
                            right_tcp[:3, 3] - previous_right_tcp[:3, 3],
                            Rotation.from_matrix(right_tcp[:3, :3] @ previous_right_tcp[:3, :3].T).as_rotvec(),
                        ]
                    ).astype(np.float32)
                )
                goal_text = (
                    f"{args.task}; target cell={args.target_cell}; direction={args.direction}; "
                    f"target context size={args.context_size}"
                )
                dataset.add_frame(
                    {
                        "observation.state": build_state_vector(
                            state, args.target_cell, args.direction, args.context_size
                        ),
                        "observation.images.right_wrist": rgb,
                        "action": action,
                        "task": goal_text,
                    }
                )
                previous_right_tcp = right_tcp.copy()
                last_sample_time = now
        return 0
    finally:
        if active and dataset is not None:
            dataset.clear_episode_buffer()
        if dataset is not None:
            dataset.finalize()
        if state_client is not None:
            state_client.close()
        if camera is not None:
            camera.close()
        if window_created:
            cv2.destroyAllWindows()


if __name__ == "__main__":
    raise SystemExit(main())
