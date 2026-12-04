#!/usr/bin/env python3
"""Read-only live-TF collision-mesh overlay; never validates a physical TCP."""
from __future__ import annotations

import argparse
import json
import struct
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import cv2
import numpy as np
import yaml
from scipy.spatial.transform import Rotation

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "src"))
from scripts.estimate_block_pointcloud import RGBDCapture, active_eye_to_hand_calibration_path

LINKS = ["openarm_right_link5", "openarm_right_link6",
         "openarm_right_link7", "openarm_right_hand",
         "openarm_right_left_finger", "openarm_right_right_finger"]
COLORS = [(220, 100, 255), (0, 230, 255), (255, 180, 0),
          (255, 255, 0), (0, 255, 100), (0, 180, 255)]


def read_binary_stl(path: Path) -> np.ndarray:
    data = path.read_bytes()
    if len(data) < 84:
        raise ValueError("STL header is truncated")
    count = struct.unpack_from("<I", data, 80)[0]
    if not count or len(data) != 84 + count * 50:
        raise ValueError("Expected a complete binary STL")
    faces = np.asarray([record[3:12] for record in
                        struct.iter_unpack("<12fH", data[84:])], dtype=float).reshape(-1, 3, 3)
    if not np.isfinite(faces).all():
        raise ValueError("Non-finite STL vertices")
    return faces


def transform_faces(faces: np.ndarray, scale: np.ndarray, origin: np.ndarray,
                    link_pose: np.ndarray) -> np.ndarray:
    vertices = np.asarray(faces) * np.asarray(scale)
    transform = np.asarray(link_pose) @ np.asarray(origin)
    return vertices @ transform[:3, :3].T + transform[:3, 3]


def read_live_snapshot() -> dict:
    # Use the ROS Python interpreter for TF, and the camera environment for imaging.
    code = '''
import json,time,numpy as np,rclpy,tf2_ros
from rclpy.node import Node
from sensor_msgs.msg import JointState
from scipy.spatial.transform import Rotation
rclpy.init();n=Node('stock_hand_mesh_read_only');b=tf2_ros.Buffer();l=tf2_ros.TransformListener(b,n);states={}
def receive(m):
 states.clear();states.update(dict(zip(m.name,m.position)))
n.create_subscription(JointState,'/joint_states',receive,10)
links=__LINKS__
try:
 deadline=time.monotonic()+5
 while time.monotonic()<deadline:
  rclpy.spin_once(n,timeout_sec=.05)
  if not states:continue
  poses={}
  try:
   for link in links:
    msg=b.lookup_transform('openarm_body_link0',link,rclpy.time.Time())
    age=(n.get_clock().now().nanoseconds-(msg.header.stamp.sec*10**9+msg.header.stamp.nanosec))/1e9
    if age<-.1 or age>.5:raise RuntimeError('Stale TF')
    t=msg.transform;T=np.eye(4);T[:3,:3]=Rotation.from_quat([t.rotation.x,t.rotation.y,t.rotation.z,t.rotation.w]).as_matrix();T[:3,3]=[t.translation.x,t.translation.y,t.translation.z];poses[link]=T.tolist()
   print(json.dumps({'poses':poses,'joints':states}));break
  except Exception:continue
 else:raise RuntimeError('Fresh live hand TF unavailable')
finally:n.destroy_node();rclpy.shutdown()
'''.replace("__LINKS__", json.dumps(LINKS))
    result = subprocess.run(
        ["bash", "-lc", "source /home/yjd/openarm_ws/scripts/activate_openarm_ws.sh >/dev/null && /usr/bin/python3 -"],
        input=code, capture_output=True, text=True, check=True, timeout=15)
    return json.loads(result.stdout)


def check_stationary(before: dict, after: dict) -> None:
    for index in range(1, 8):
        name = f"openarm_right_joint{index}"
        if abs(after["joints"][name] - before["joints"][name]) > np.deg2rad(.5):
            raise ValueError("Arm moved during imaging; discard overlay")
    name = "openarm_right_finger_joint1"
    if abs(after["joints"][name] - before["joints"][name]) > .001:
        raise ValueError("Gripper moved during imaging; discard overlay")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "logs/stock_hand_mesh_overlay.png")
    parser.add_argument("--frames", type=int, default=8)
    parser.add_argument("--split", action="store_true",
                        help="Also save same-frame raw/upstream/wrist/tool comparison panels")
    args = parser.parse_args()
    if args.frames < 5:
        parser.error("at least five camera frames are required")
    calibration_path = active_eye_to_hand_calibration_path()
    cal = yaml.safe_load(calibration_path.read_text())
    before = read_live_snapshot()
    camera = RGBDCapture(640, 480, 30, serial=str(cal["camera"]["camera_serial"]))
    camera.start()
    try:
        import pyrealsense2 as rs
        intrinsics = camera.profile.get_stream(rs.stream.color).as_video_stream_profile().get_intrinsics()
        expected = cal["camera_intrinsics"]
        for key in ("width", "height", "fx", "fy", "ppx", "ppy"):
            if abs(getattr(intrinsics, key) - expected[key]) > 1e-5:
                raise ValueError("Camera intrinsics do not match active calibration")
        for _ in range(args.frames):
            color, _ = camera.read()
    finally:
        camera.stop()
    after = read_live_snapshot()
    check_stationary(before, after)
    robot = ET.parse("/home/yjd/openarm_ws/generated/v10_bimanual.urdf").getroot()
    camera_from_base = np.linalg.inv(np.asarray(cal["calibration"]["T_base_camera"]["matrix"]))
    layer = color.copy()
    groups = {name: color.copy() for name in ("parent_wrist", "last_wrist", "gripper")}
    parts = {}
    for link, bgr in zip(LINKS, COLORS):
        group = ("parent_wrist" if link in LINKS[:2] else
                 "last_wrist" if link == "openarm_right_link7" else "gripper")
        collision = robot.find(f"link[@name='{link}']/collision")
        mesh = collision.find("geometry/mesh")
        filename = mesh.get("filename")
        prefix = "package://openarm_description/"
        if not filename.startswith(prefix):
            raise ValueError("Unexpected stock mesh package")
        asset = Path("/home/yjd/openarm_ws/install/openarm_description/share/openarm_description") / filename[len(prefix):]
        origin = np.eye(4)
        element = collision.find("origin")
        if element is not None:
            origin[:3, 3] = [float(x) for x in element.get("xyz", "0 0 0").split()]
            origin[:3, :3] = Rotation.from_euler("xyz", [float(x) for x in element.get("rpy", "0 0 0").split()]).as_matrix()
        scale = np.asarray([float(x) for x in mesh.get("scale", "1 1 1").split()])
        faces = transform_faces(read_binary_stl(asset), scale, origin,
                                camera_from_base @ np.asarray(before["poses"][link]))
        drawn = 0
        for triangle in faces:
            if np.any(triangle[:, 2] <= .02):
                continue
            uv = triangle[:, :2] / triangle[:, 2, None]
            uv = uv * [intrinsics.fx, intrinsics.fy] + [intrinsics.ppx, intrinsics.ppy]
            if not np.isfinite(uv).all() or np.any(np.abs(uv) > 100000):
                continue
            if (uv[:, 0].max() < 0 or uv[:, 0].min() >= color.shape[1] or
                    uv[:, 1].max() < 0 or uv[:, 1].min() >= color.shape[0]):
                continue
            polygon = [np.rint(uv).astype(np.int32)]
            cv2.polylines(layer, polygon, True, bgr, 1, cv2.LINE_AA)
            cv2.polylines(groups[group], polygon, True, bgr, 1, cv2.LINE_AA)
            drawn += 1
        parts[link] = {"mesh": str(asset), "triangles_drawn": drawn}
    overlay = cv2.addWeighted(layer, .65, color, .35, 0)
    for index, (link, bgr) in enumerate(zip(LINKS, COLORS)):
        cv2.putText(overlay, link.removeprefix("openarm_right_"), (8, 20 + 20 * index),
                    cv2.FONT_HERSHEY_SIMPLEX, .5, bgr, 1, cv2.LINE_AA)
    cv2.putText(overlay, "MODEL ONLY - physical alignment unverified", (8, 20 + 20 * len(LINKS)),
                cv2.FONT_HERSHEY_SIMPLEX, .5, (0, 200, 255), 1, cv2.LINE_AA)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    if not cv2.imwrite(str(args.output), overlay):
        raise RuntimeError("Failed to write overlay")
    split_path = None
    if args.split:
        panels = [color.copy()] + [cv2.addWeighted(groups[name], .65, color, .35, 0)
                                  for name in ("parent_wrist", "last_wrist", "gripper")]
        labels = ["RAW - same camera frame", "PARENT WRIST - link5 / link6",
                  "LAST WRIST - link7", "TOOL - hand and fingers"]
        for panel, label in zip(panels, labels):
            cv2.rectangle(panel, (0, 0), (panel.shape[1], 28), (25, 25, 25), -1)
            cv2.putText(panel, label, (8, 20), cv2.FONT_HERSHEY_SIMPLEX,
                        .5, (255, 255, 255), 1, cv2.LINE_AA)
        sheet = np.vstack((np.hstack(panels[:2]), np.hstack(panels[2:])))
        split_path = args.output.with_name(args.output.stem + "_split.png")
        if not cv2.imwrite(str(split_path), sheet):
            raise RuntimeError("Failed to write comparison panels")
    payload = {"read_only": True, "physical_alignment_verified": False,
               "calibration_file": str(calibration_path), "parts": parts,
               "before": before, "after": after,
               "split_image": str(split_path) if split_path else None}
    args.output.with_suffix(".json").write_text(json.dumps(payload, indent=2) + "\n")
    print(json.dumps({"image": str(args.output), "split_image": payload["split_image"],
                      "parts": parts, "physical_alignment_verified": False}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
