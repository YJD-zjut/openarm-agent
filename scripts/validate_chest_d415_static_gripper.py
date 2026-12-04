#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

import cv2
import numpy as np
import yaml

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))
sys.path.insert(0, str(REPO_ROOT / "src"))

from scripts.estimate_block_pointcloud import RGBDCapture, active_eye_to_hand_calibration_path
from scripts.check_can_motor_feedback import capture_feedback
from scripts.validate_eye_to_hand_calibration import LiveStateFkProjector


def project_base_point(point_base: np.ndarray, base_camera: np.ndarray,
                       intrinsics: dict) -> tuple[float, float, float]:
    point_camera = np.linalg.inv(base_camera) @ np.append(point_base, 1.)
    z = float(point_camera[2])
    if z <= 0:
        return float("nan"), float("nan"), z
    u = float(intrinsics["fx"] * point_camera[0] / z + intrinsics["ppx"])
    v = float(intrinsics["fy"] * point_camera[1] / z + intrinsics["ppy"])
    return u, v, z


def read_ros_right_joints() -> list[float]:
    command = (
        "source /home/yjd/openarm_ws/scripts/activate_openarm_ws.sh >/dev/null && "
        "/usr/bin/python3 /home/yjd/openarm_skill_graph_demo/scripts/read_current_joint_state.py "
        "--arm-side right --timeout-sec 3.0"
    )
    result = subprocess.run(["bash", "-lc", command], check=True, capture_output=True, text=True)
    joints = json.loads(result.stdout)["joints"]
    if len(joints) != 7:
        raise ValueError("ROS right joint state must have seven positions")
    return [float(value) for value in joints]


def main() -> int:
    parser = argparse.ArgumentParser(description="Read-only D415/FK overlay; motor state must be separately captured")
    parser.add_argument("--snapshot", type=Path,
                        help="Use a previous CAN snapshot; omit to query motors before and after imaging")
    parser.add_argument("--ros-joints", action="store_true",
                        help="Read right joints from ROS before and after imaging while bringup owns CAN")
    parser.add_argument("--frames", type=int, default=5)
    parser.add_argument("--nominal-contact-center-m", type=float, nargs=3,
                        help="Read-only unverified model offset in hand_tcp coordinates; never enables grasping")
    parser.add_argument("--output", type=Path, default=REPO_ROOT / "logs" / "d415_gripper_fk_overlay.png")
    parser.add_argument("--calibration", type=Path, default=active_eye_to_hand_calibration_path(),
                        help="Chest camera extrinsic YAML (defaults to config/calibration.yaml)")
    args = parser.parse_args()
    if args.frames < 1:
        parser.error("--frames must be positive")
    if args.nominal_contact_center_m is not None and not np.isfinite(args.nominal_contact_center_m).all():
        parser.error("contact-center offset must be finite")
    if args.snapshot and args.ros_joints:
        parser.error("select either --snapshot or --ros-joints")
    if args.ros_joints:
        snapshot = {"mode": "ros_joint_states", "buses": {"can0": {"joints_rad": read_ros_right_joints()}}}
    else:
        snapshot = (json.loads(args.snapshot.read_text(encoding="utf-8")) if args.snapshot
                    else capture_feedback())
        if snapshot.get("mode") != "state_query_only":
            raise ValueError("expected a read-only CAN state snapshot")
    calibration = yaml.safe_load(args.calibration.read_text())
    base_camera = np.asarray(calibration["calibration"]["T_base_camera"]["matrix"], dtype=float)
    intrinsics = calibration["camera_intrinsics"]
    fk = LiveStateFkProjector(
        REPO_ROOT.parent / "openarm_ws" / "generated" / "v10_bimanual.urdf",
        args.snapshot or args.output, "right", "openarm_body_link0", [],
    )
    camera = RGBDCapture(640, 480, 30, serial=calibration["camera"]["camera_serial"])
    camera.start()
    try:
        for _ in range(args.frames):
            color, _ = camera.read()
    finally:
        camera.stop()
    after_snapshot = (None if args.snapshot else
                      {"mode": "ros_joint_states", "buses": {"can0": {"joints_rad": read_ros_right_joints()}}}
                      if args.ros_joints else capture_feedback())
    max_joint_change = None
    if after_snapshot is not None:
        buses = ("can0",) if args.ros_joints else ("can0", "can1")
        max_joint_change = max(
            max(abs(a - b) for a, b in zip(snapshot["buses"][bus]["joints_rad"],
                                           after_snapshot["buses"][bus]["joints_rad"]))
            for bus in buses
        )
        if max_joint_change > np.deg2rad(0.5 if args.ros_joints else 1.):
            raise RuntimeError(f"joint pose changed {np.rad2deg(max_joint_change):.2f} deg during imaging")

    overlay = color.copy()
    projections = {}
    assignments = (("can0", "can1", (0, 255, 255)),) if args.ros_joints else (
        ("can0", "can1", (0, 255, 255)), ("can1", "can0", (255, 0, 255)))
    for right_bus, left_bus, bgr in assignments:
        joints = {}
        for side, bus in (("right", right_bus), ("left", left_bus)):
            if args.ros_joints and side == "left":
                continue
            values = snapshot["buses"][bus]["joints_rad"]
            if len(values) != 7:
                raise ValueError(f"{bus} must contain seven arm joints")
            joints.update({f"openarm_{side}_joint{index + 1}": value
                           for index, value in enumerate(values)})
        key = f"right={right_bus},left={left_bus}"
        projections[key] = {}
        for side in (("right",) if args.ros_joints else ("right", "left")):
            for link in (f"openarm_{side}_hand", f"openarm_{side}_hand_tcp"):
                point_base = fk._fk(link, joints)[:3, 3]
                u, v, z = project_base_point(point_base, base_camera, intrinsics)
                projections[key][link] = {
                    "base_xyz_m": point_base.tolist(), "pixel_uv": [u, v], "camera_z_m": z,
                    "in_frame": bool(0 <= u < 640 and 0 <= v < 480),
                }
                if 0 <= u < 640 and 0 <= v < 480:
                    cv2.circle(overlay, (round(u), round(v)), 6, bgr, 2)
                    cv2.putText(overlay, f"{side[0].upper()} {'TCP' if link.endswith('tcp') else 'hand'} {right_bus}",
                                (round(u) + 8, round(v) - 7), cv2.FONT_HERSHEY_SIMPLEX,
                                .45, bgr, 1, cv2.LINE_AA)
            if args.nominal_contact_center_m is not None:
                tcp = fk._fk(f"openarm_{side}_hand_tcp", joints)
                point_base = (tcp @ np.append(args.nominal_contact_center_m, 1.))[:3]
                u, v, z = project_base_point(point_base, base_camera, intrinsics)
                visible = bool(0 <= u < 640 and 0 <= v < 480)
                projections[key][f"{side}_nominal_contact_center"] = {
                    "base_xyz_m": point_base.tolist(), "pixel_uv": [u, v],
                    "camera_z_m": z, "in_frame": visible,
                    "tcp_offset_m": args.nominal_contact_center_m,
                    "physical_center_verified": False,
                }
                if visible:
                    cv2.drawMarker(overlay, (round(u), round(v)), (0, 160, 255),
                                   cv2.MARKER_CROSS, 18, 2)
        if args.nominal_contact_center_m is not None:
            cv2.putText(overlay, "Orange cross: MODEL contact center - UNVERIFIED",
                        (8, 22), cv2.FONT_HERSHEY_SIMPLEX, .5, (0, 160, 255), 1, cv2.LINE_AA)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(args.output), overlay)
    result_path = args.output.with_suffix(".json")
    result_path.write_text(json.dumps({"base_frame_verified": False,
                                       "calibration_file": str(args.calibration),
                                       "snapshot": snapshot,
                                       "after_snapshot": after_snapshot,
                                       "max_joint_change_rad": max_joint_change,
                                       "projections": projections}, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"image": str(args.output), "projection": str(result_path),
                      "max_joint_change_rad": max_joint_change, "projections": projections}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
