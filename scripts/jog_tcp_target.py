#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import math
import os
import subprocess
import sys
from pathlib import Path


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


sanitize_python_path()

from scipy.spatial.transform import Rotation


REPO_ROOT = Path(__file__).resolve().parents[1]
ROS_PYTHON = "/usr/bin/python3"


def run_capture(cmd: list[str]) -> str:
    result = subprocess.run(cmd, cwd=REPO_ROOT, capture_output=True, text=True, check=True)
    return result.stdout


def read_tf(base_frame: str, target_link: str) -> dict:
    out = run_capture(
        [
            ROS_PYTHON,
            str(REPO_ROOT / "scripts" / "read_tf_pose.py"),
            "--base-frame",
            base_frame,
            "--target-link",
            target_link,
        ]
    )
    return json.loads(out)


def solve_ik(
    arm_side: str,
    xyz: list[float],
    rpy: list[float],
    orientation_mode: str,
    orientation_weight: float,
    regularization_weight: float,
) -> dict:
    output = Path("/tmp/openarm_jog_tcp_ik_solution.json")
    current_out = run_capture(
        [
            ROS_PYTHON,
            str(REPO_ROOT / "scripts" / "read_current_joint_state.py"),
            "--arm-side",
            arm_side,
            "--timeout-sec",
            "3.0",
        ]
    )
    current_joints = json.loads(current_out)["joints"]
    template_path = Path("/tmp/openarm_jog_tcp_template.yaml")
    template_path.write_text(
        json.dumps(
            {
                "teaching_points": {
                    "points": {
                        "current_jog": {
                            "joints_rad": {
                                f"joint_{idx}": float(value)
                                for idx, value in enumerate(current_joints, start=1)
                            }
                        }
                    }
                }
            }
        ),
        encoding="utf-8",
    )
    cmd = [
        ROS_PYTHON,
        str(REPO_ROOT / "scripts" / "visual_template_joint_target.py"),
        "--arm-side",
        arm_side,
        "--template-point",
        "current_jog",
        "--teaching-points",
        str(template_path),
        "--target-link",
        "openarm_right_hand_tcp" if arm_side == "right" else "openarm_left_hand_tcp",
        "--x",
        f"{xyz[0]:.6f}",
        "--y",
        f"{xyz[1]:.6f}",
        "--z",
        f"{xyz[2]:.6f}",
        "--position-weight",
        "50.0",
        "--orientation-weight",
        f"{orientation_weight:.4f}",
        "--regularization-weight",
        f"{regularization_weight:.4f}",
        "--max-template-delta-deg",
        "8.0",
        "--skip-moveit-plan-check",
        "--output-json",
        str(output),
    ]
    subprocess.run(cmd, cwd=REPO_ROOT, check=True)
    payload = json.loads(output.read_text(encoding="utf-8"))
    payload["start_joints"] = current_joints
    payload["solved_joints"] = payload["solved_joints_rad"]
    return payload


def execute_joints(
    arm_side: str,
    joints: list[float],
    duration: float,
    start_hold: float,
    post_hold: float,
    goal_tolerance: float,
    verify_tolerance: float,
) -> None:
    cmd = [
        ROS_PYTHON,
        str(REPO_ROOT / "scripts" / "send_trajectory_joint_target.py"),
        "--arm-side",
        arm_side,
        "--joints",
        *[f"{value:.12f}" for value in joints],
        "--duration",
        f"{duration:.2f}",
        "--start-hold",
        f"{start_hold:.2f}",
        "--post-hold",
        f"{post_hold:.2f}",
        "--steps",
        "1",
        "--goal-tolerance",
        f"{goal_tolerance:.5f}",
        "--verify-tolerance",
        f"{verify_tolerance:.5f}",
    ]
    subprocess.run(cmd, cwd=REPO_ROOT, check=True)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Jog an arm TCP by a small Cartesian delta using IK.")
    parser.add_argument("--arm-side", choices=["right", "left"], required=True)
    parser.add_argument("--base-frame", default="openarm_body_link0")
    parser.add_argument("--target-link", default=None)
    parser.add_argument("--dx", type=float, default=0.0)
    parser.add_argument("--dy", type=float, default=0.0)
    parser.add_argument("--dz", type=float, default=0.0)
    parser.add_argument("--dyaw-deg", type=float, default=0.0)
    parser.add_argument("--frame", choices=["base", "tcp"], default="base")
    parser.add_argument("--max-step-m", type=float, default=0.004)
    parser.add_argument("--max-yaw-deg", type=float, default=3.0)
    parser.add_argument("--max-joint-delta-deg", type=float, default=8.0)
    parser.add_argument("--orientation-mode", choices=["fixed", "preserve_current"], default="fixed")
    parser.add_argument("--orientation-weight", type=float, default=0.08)
    parser.add_argument("--regularization-weight", type=float, default=0.08)
    parser.add_argument("--duration", type=float, default=3.0)
    parser.add_argument("--start-hold", type=float, default=0.5)
    parser.add_argument("--post-hold", type=float, default=2.0)
    parser.add_argument("--joint-goal-tolerance", type=float, default=0.025)
    parser.add_argument("--joint-verify-tolerance", type=float, default=0.025)
    parser.add_argument("--tcp-verify-tolerance", type=float, default=0.005)
    parser.add_argument("--execute", action="store_true")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    target_link = args.target_link or (
        "openarm_right_hand_tcp" if args.arm_side == "right" else "openarm_left_hand_tcp"
    )
    delta_norm = math.sqrt(args.dx * args.dx + args.dy * args.dy + args.dz * args.dz)
    if delta_norm > args.max_step_m + 1e-12:
        raise ValueError(f"Requested translation {delta_norm:.4f}m exceeds --max-step-m {args.max_step_m:.4f}m")
    if abs(args.dyaw_deg) > args.max_yaw_deg:
        raise ValueError(f"Requested yaw {args.dyaw_deg:.2f}deg exceeds --max-yaw-deg {args.max_yaw_deg:.2f}deg")
    if abs(args.dyaw_deg) > 1e-12:
        raise NotImplementedError("TCP yaw jog is not enabled yet; use dx/dy/dz first.")

    pose = read_tf(args.base_frame, target_link)
    xyz = [float(v) for v in pose["translation_xyz"]]
    rot = Rotation.from_quat(pose["quaternion_xyzw"])
    delta = [args.dx, args.dy, args.dz]
    if args.frame == "tcp":
        delta = (rot.as_matrix() @ delta).tolist()
    target_xyz = [xyz[idx] + float(delta[idx]) for idx in range(3)]
    target_rot = Rotation.from_euler("z", math.radians(args.dyaw_deg)) * rot
    target_rpy = target_rot.as_euler("xyz").tolist()

    solution = solve_ik(
        args.arm_side,
        target_xyz,
        target_rpy,
        args.orientation_mode,
        args.orientation_weight,
        args.regularization_weight,
    )
    start = [float(v) for v in solution["start_joints"]]
    solved = [float(v) for v in solution["solved_joints"]]
    max_delta_deg = max(abs(a - b) for a, b in zip(start, solved)) * 180.0 / math.pi
    print(
        json.dumps(
            {
                "arm_side": args.arm_side,
                "target_link": target_link,
                "frame": args.frame,
                "current_xyz": [round(v, 5) for v in xyz],
                "target_xyz": [round(v, 5) for v in target_xyz],
                "delta_m": [round(v, 5) for v in delta],
                "dyaw_deg": args.dyaw_deg,
                "max_joint_delta_deg": round(max_delta_deg, 3),
                "execute": bool(args.execute),
            },
            ensure_ascii=False,
        )
    )
    if max_delta_deg > args.max_joint_delta_deg:
        raise RuntimeError(
            f"IK joint delta {max_delta_deg:.2f}deg exceeds limit {args.max_joint_delta_deg:.2f}deg"
        )
    if args.execute:
        execute_joints(
            args.arm_side,
            solved,
            args.duration,
            args.start_hold,
            args.post_hold,
            args.joint_goal_tolerance,
            args.joint_verify_tolerance,
        )
        actual_pose = read_tf(args.base_frame, target_link)
        actual_xyz = [float(v) for v in actual_pose["translation_xyz"]]
        tcp_error = math.sqrt(sum((actual_xyz[idx] - target_xyz[idx]) ** 2 for idx in range(3)))
        print(
            json.dumps(
                {
                    "actual_xyz": [round(v, 5) for v in actual_xyz],
                    "tcp_error_m": round(tcp_error, 6),
                    "tcp_verify_tolerance_m": args.tcp_verify_tolerance,
                },
                ensure_ascii=False,
            )
        )
        if tcp_error > args.tcp_verify_tolerance:
            raise RuntimeError(
                f"Actual TCP error {tcp_error:.4f}m exceeds tolerance {args.tcp_verify_tolerance:.4f}m"
            )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
