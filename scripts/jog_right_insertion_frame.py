#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import math
import subprocess
import sys
from pathlib import Path

import yaml


REPO_ROOT = Path(__file__).resolve().parents[1]
SRC_ROOT = REPO_ROOT / "src"
if str(SRC_ROOT) not in sys.path:
    sys.path.insert(0, str(SRC_ROOT))

from alignment.insertion_frame import build_insertion_frame, compose_offset  # noqa: E402


ROS_PYTHON = "/usr/bin/python3"
ACTIVATE = "/home/yjd/openarm_ws/scripts/activate_openarm_ws.sh"


def load_teaching_joints(point_name: str, teaching_points: Path) -> list[float]:
    payload = yaml.safe_load(teaching_points.read_text(encoding="utf-8")) or {}
    spec = payload.get("teaching_points", {}).get("points", {}).get(point_name)
    if not spec:
        raise KeyError(f"Teaching point not found: {point_name}")
    joints = spec.get("joints_rad", {})
    return [float(joints[f"joint_{idx}"]) for idx in range(1, 8)]


def teaching_point_tcp(point_name: str, teaching_points: Path) -> list[float]:
    cmd = [
        ROS_PYTHON,
        str(REPO_ROOT / "scripts" / "teaching_point_tcp.py"),
        "--arm-side",
        "right",
        "--point-name",
        point_name,
        "--teaching-points",
        str(teaching_points),
        "--target-link",
        "openarm_right_hand_tcp",
    ]
    shell = f"source {ACTIVATE} >/dev/null && " + " ".join(cmd)
    out = subprocess.check_output(["bash", "-lc", shell], cwd=REPO_ROOT, text=True)
    payload = json.loads(out)
    return [float(v) for v in payload["translation_xyz"]]


def read_current_tcp() -> list[float]:
    shell = (
        f"source {ACTIVATE} >/dev/null && "
        f"{ROS_PYTHON} {REPO_ROOT / 'scripts' / 'read_tf_pose.py'} "
        "--base-frame openarm_body_link0 --target-link openarm_right_hand_tcp"
    )
    out = subprocess.check_output(["bash", "-lc", shell], cwd=REPO_ROOT, text=True)
    payload = json.loads(out)
    return [float(v) for v in payload["translation_xyz"]]


def run_jog(delta_xyz: list[float], args: argparse.Namespace) -> None:
    cmd = [
        ROS_PYTHON,
        str(REPO_ROOT / "scripts" / "jog_tcp_target.py"),
        "--arm-side",
        "right",
        "--base-frame",
        "openarm_body_link0",
        "--target-link",
        "openarm_right_hand_tcp",
        "--dx",
        f"{delta_xyz[0]:.8f}",
        "--dy",
        f"{delta_xyz[1]:.8f}",
        "--dz",
        f"{delta_xyz[2]:.8f}",
        "--frame",
        "base",
        "--max-step-m",
        f"{args.max_step_mm / 1000.0 + 1e-6:.8f}",
        "--max-joint-delta-deg",
        f"{args.max_joint_delta_deg:.3f}",
        "--orientation-mode",
        "fixed",
        "--orientation-weight",
        f"{args.orientation_weight:.4f}",
        "--regularization-weight",
        f"{args.regularization_weight:.4f}",
        "--duration",
        f"{args.duration:.2f}",
        "--start-hold",
        f"{args.start_hold:.2f}",
    ]
    if args.execute_real:
        cmd.append("--execute")
    shell = "source /home/yjd/openarm_ws/scripts/activate_openarm_ws.sh >/dev/null && " + " ".join(cmd)
    subprocess.run(["bash", "-lc", shell], cwd=REPO_ROOT, check=True)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Jog right TCP in insertion-frame lateral/insert axes.")
    parser.add_argument("--teaching-points", type=Path, default=REPO_ROOT / "config" / "teaching_points.yaml")
    parser.add_argument("--pre-insert-point", default="right_pre_insert_pose")
    parser.add_argument("--insert-point", default="right_insert_pose")
    parser.add_argument("--d1-mm", type=float, default=0.0, help="Motion along lateral_axis_1.")
    parser.add_argument("--d2-mm", type=float, default=0.0, help="Motion along lateral_axis_2.")
    parser.add_argument("--insert-mm", type=float, default=0.0, help="Motion along insert_axis. Keep 0 for calibration.")
    parser.add_argument("--max-step-mm", type=float, default=1.0)
    parser.add_argument("--max-joint-delta-deg", type=float, default=4.0)
    parser.add_argument("--orientation-weight", type=float, default=0.12)
    parser.add_argument("--regularization-weight", type=float, default=0.12)
    parser.add_argument("--duration", type=float, default=4.0)
    parser.add_argument("--start-hold", type=float, default=0.5)
    parser.add_argument("--execute-real", action="store_true")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    request_norm_mm = math.sqrt(args.d1_mm * args.d1_mm + args.d2_mm * args.d2_mm + args.insert_mm * args.insert_mm)
    if request_norm_mm > args.max_step_mm + 1e-9:
        raise ValueError(f"Requested step {request_norm_mm:.3f} mm exceeds --max-step-mm {args.max_step_mm:.3f} mm")
    pre_xyz = teaching_point_tcp(args.pre_insert_point, args.teaching_points)
    insert_xyz = teaching_point_tcp(args.insert_point, args.teaching_points)
    frame = build_insertion_frame(pre_xyz, insert_xyz)
    delta_xyz = compose_offset(
        frame,
        lateral_1_m=args.d1_mm / 1000.0,
        lateral_2_m=args.d2_mm / 1000.0,
        insert_m=args.insert_mm / 1000.0,
    )
    current_xyz = read_current_tcp()
    target_xyz = [current_xyz[idx] + delta_xyz[idx] for idx in range(3)]
    payload = {
        "execute_real": bool(args.execute_real),
        "pre_insert_xyz": pre_xyz,
        "insert_xyz": insert_xyz,
        "insertion_frame": frame.as_dict(),
        "request_mm": {"d1": args.d1_mm, "d2": args.d2_mm, "insert": args.insert_mm},
        "delta_xyz_m": delta_xyz,
        "current_xyz": current_xyz,
        "target_xyz": target_xyz,
    }
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    run_jog(delta_xyz, args)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
