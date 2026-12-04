#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import shlex
import subprocess
import sys
from pathlib import Path

import numpy as np
from scipy.spatial.transform import Rotation


REPO_ROOT = Path(__file__).resolve().parents[1]
OPENARM_WS = Path("/home/yjd/openarm_ws")
ACTIVATE = OPENARM_WS / "scripts" / "activate_openarm_ws.sh"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Convert a grasp-face candidate JSON into a MoveIt TCP pose plan-only request."
    )
    parser.add_argument("--grasp-json", type=Path, required=True)
    parser.add_argument("--candidate-index", type=int, default=0)
    parser.add_argument(
        "--mode",
        choices=["pregrasp", "grasp"],
        default="pregrasp",
        help="pregrasp backs off further along the approach axis; grasp uses the candidate pose directly.",
    )
    parser.add_argument("--pregrasp-extra-m", type=float, default=0.040)
    parser.add_argument(
        "--spin-deg",
        type=float,
        default=0.0,
        help="Rotate the TCP frame around the local approach axis without changing the approach direction.",
    )
    parser.add_argument("--position-tolerance", type=float, default=0.020)
    parser.add_argument("--orientation-tolerance", type=float, default=0.35)
    parser.add_argument("--yaw-tolerance", type=float, default=0.70)
    parser.add_argument("--orientation-weight", type=float, default=0.25)
    parser.add_argument("--execute-duration", type=float, default=12.0)
    parser.add_argument("--target-link", default=None)
    parser.add_argument("--output", type=Path, default=None)
    parser.add_argument("--run-plan", action="store_true", help="Run safe_move_to_pose.py in --plan-only mode.")
    return parser.parse_args()


def shell_join(parts: list[str]) -> str:
    return " ".join(shlex.quote(part) for part in parts)


def main() -> int:
    args = parse_args()
    payload = json.loads(args.grasp_json.read_text(encoding="utf-8"))
    candidates = payload.get("candidates") or []
    if not candidates:
        raise RuntimeError(f"No candidates in {args.grasp_json}")
    if args.candidate_index < 0 or args.candidate_index >= len(candidates):
        raise IndexError(f"candidate-index {args.candidate_index} out of range 0..{len(candidates) - 1}")

    candidate = candidates[args.candidate_index]
    arm = str(payload["arm"])
    T_world_grasp = np.asarray(candidate["T_world_grasp"], dtype=np.float64)
    if T_world_grasp.shape != (4, 4):
        raise ValueError(f"Expected 4x4 T_world_grasp, got {T_world_grasp.shape}")

    target_xyz = T_world_grasp[:3, 3].copy()
    approach_axis = np.asarray(candidate["approach_axis_world"], dtype=np.float64)
    approach_norm = float(np.linalg.norm(approach_axis))
    if approach_norm < 1e-9:
        raise ValueError("Candidate approach_axis_world is near zero")
    approach_axis /= approach_norm
    if args.mode == "pregrasp":
        target_xyz = target_xyz - approach_axis * float(args.pregrasp_extra_m)

    spin = Rotation.from_euler("z", float(args.spin_deg), degrees=True).as_matrix()
    target_rotation = T_world_grasp[:3, :3] @ spin
    target_rpy = Rotation.from_matrix(target_rotation).as_euler("xyz")
    target_link = args.target_link or f"openarm_{arm}_hand_tcp"
    move_cmd = [
        "/usr/bin/python3",
        str(REPO_ROOT / "scripts" / "safe_move_to_pose.py"),
        arm,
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
        str(payload.get("target_frame", "openarm_body_link0")),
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
        "--plan-only",
    ]
    ros_shell_cmd = f"source {shlex.quote(str(ACTIVATE))} >/dev/null && {shell_join(move_cmd)}"
    result = {
        "stage": "moveit_grasp_face_plan",
        "mode": args.mode,
        "grasp_json": str(args.grasp_json),
        "candidate_index": int(args.candidate_index),
        "arm": arm,
        "target_link": target_link,
        "selected_face": candidate["face"],
        "spin_deg": float(args.spin_deg),
        "blocked_connectors": candidate.get("blocked_connectors", []),
        "avoid_connectors": payload.get("avoid_connectors", []),
        "target_xyz": [float(v) for v in target_xyz],
        "target_rpy_xyz_rad": [float(v) for v in target_rpy],
        "approach_axis_world": [float(v) for v in approach_axis],
        "command": ros_shell_cmd,
    }
    text = json.dumps(result, ensure_ascii=False, indent=2)
    if args.output is not None:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(text + "\n", encoding="utf-8")
    print(text)

    if args.run_plan:
        completed = subprocess.run(["bash", "-lc", ros_shell_cmd], cwd=REPO_ROOT, check=False)
        return int(completed.returncode)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
