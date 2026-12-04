#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import shlex
import subprocess
import sys
from pathlib import Path

import yaml
from scipy.spatial.transform import Rotation


REPO_ROOT = Path(__file__).resolve().parents[1]
OPENARM_WS = Path("/home/yjd/openarm_ws")
ACTIVATE = OPENARM_WS / "scripts" / "activate_openarm_ws.sh"


def load_yaml(path: Path) -> dict:
    return yaml.safe_load(path.read_text(encoding="utf-8")) or {}


def shell_join(parts: list[str]) -> str:
    return " ".join(shlex.quote(str(part)) for part in parts)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Plan or execute a wrist-camera acquisition pose from a detected block base pose."
    )
    parser.add_argument("--grasp-json", type=Path, required=True, help="Output from plan_grasp_faces_from_cad_pose.py.")
    parser.add_argument("--arm", choices=["right", "left"], default="right")
    parser.add_argument("--robot-config", type=Path, default=REPO_ROOT / "config" / "robot_config.yaml")
    parser.add_argument("--target-link", default=None)
    parser.add_argument("--position-tolerance", type=float, default=0.030)
    parser.add_argument("--orientation-tolerance", type=float, default=0.80)
    parser.add_argument("--yaw-tolerance", type=float, default=1.50)
    parser.add_argument("--orientation-weight", type=float, default=0.10)
    parser.add_argument("--execute-duration", type=float, default=16.0)
    parser.add_argument("--final-hold-duration", type=float, default=2.0)
    parser.add_argument("--min-z", type=float, default=0.34, help="Clamp target TCP z to at least this value.")
    parser.add_argument("--output", type=Path, default=None)
    parser.add_argument("--run-plan", action="store_true", help="Run safe_move_to_pose.py in plan-only mode.")
    parser.add_argument("--execute", action="store_true", help="Execute the acquisition pose on the real robot.")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    if args.run_plan and args.execute:
        raise ValueError("Use only one of --run-plan or --execute")

    grasp_payload = json.loads(args.grasp_json.read_text(encoding="utf-8"))
    block_xyz = [float(v) for v in grasp_payload["center_base_xyz"]]

    robot_cfg = load_yaml(args.robot_config)["robot"]
    acquisition = robot_cfg["wrist_acquisition"][args.arm]
    offset = acquisition["tcp_offset_from_block_base_xyz"]
    quat = acquisition["tcp_quaternion_xyzw"]

    target_xyz = [
        block_xyz[0] + float(offset["x"]),
        block_xyz[1] + float(offset["y"]),
        max(float(args.min_z), block_xyz[2] + float(offset["z"])),
    ]
    target_quat_xyzw = [
        float(quat["x"]),
        float(quat["y"]),
        float(quat["z"]),
        float(quat["w"]),
    ]
    target_rpy = Rotation.from_quat(target_quat_xyzw).as_euler("xyz")
    target_link = args.target_link or f"openarm_{args.arm}_hand_tcp"

    move_cmd = [
        "/usr/bin/python3",
        REPO_ROOT / "scripts" / "safe_move_to_pose.py",
        args.arm,
        f"{target_xyz[0]:.6f}",
        f"{target_xyz[1]:.6f}",
        f"{target_xyz[2]:.6f}",
        "--roll",
        f"{target_rpy[0]:.8f}",
        "--pitch",
        f"{target_rpy[1]:.8f}",
        "--yaw",
        f"{target_rpy[2]:.8f}",
        "--frame-id",
        str(grasp_payload.get("target_frame", "openarm_body_link0")),
        "--orientation-mode",
        "fixed",
        "--target-link",
        target_link,
        "--position-tolerance",
        f"{args.position_tolerance:.4f}",
        "--orientation-tolerance",
        f"{args.orientation_tolerance:.4f}",
        "--yaw-tolerance",
        f"{args.yaw_tolerance:.4f}",
        "--orientation-weight",
        f"{args.orientation_weight:.4f}",
        "--execute-duration",
        f"{args.execute_duration:.2f}",
        "--final-hold-duration",
        f"{args.final_hold_duration:.2f}",
    ]
    if args.run_plan or not args.execute:
        move_cmd.append("--plan-only")

    ros_shell_cmd = f"source {shlex.quote(str(ACTIVATE))} >/dev/null && {shell_join(move_cmd)}"
    result = {
        "stage": "wrist_acquisition_pose",
        "arm": args.arm,
        "grasp_json": str(args.grasp_json),
        "block_xyz": block_xyz,
        "offset_xyz": [float(offset["x"]), float(offset["y"]), float(offset["z"])],
        "target_xyz": target_xyz,
        "target_quaternion_xyzw": target_quat_xyzw,
        "target_rpy_xyz_rad": [float(v) for v in target_rpy],
        "target_link": target_link,
        "reference_teaching_point": acquisition.get("reference_teaching_point"),
        "command": ros_shell_cmd,
    }

    text = json.dumps(result, ensure_ascii=False, indent=2)
    if args.output is not None:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(text + "\n", encoding="utf-8")
    print(text)

    if args.run_plan or args.execute:
        completed = subprocess.run(["bash", "-lc", ros_shell_cmd], cwd=REPO_ROOT, check=False)
        return int(completed.returncode)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
