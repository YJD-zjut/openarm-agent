#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

import numpy as np
from scipy.spatial.transform import Rotation

REPO_ROOT = Path(__file__).resolve().parents[1]
SRC_ROOT = REPO_ROOT / "src"
if str(SRC_ROOT) not in sys.path:
    sys.path.insert(0, str(SRC_ROOT))

from calibration.transform_utils import invert_transform, matrix_to_dict, translation_quaternion_from_matrix  # noqa: E402


def load_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def matrix_from_payload(payload: dict[str, Any]) -> np.ndarray:
    if payload.get("matrix") is not None:
        return np.asarray(payload["matrix"], dtype=np.float64)
    matrix = np.eye(4, dtype=np.float64)
    matrix[:3, :3] = Rotation.from_quat(payload["quaternion"]).as_matrix()
    matrix[:3, 3] = np.asarray(payload["translation"], dtype=np.float64)
    return matrix


def matrix_from_xyz_rpy(xyz: list[float], rpy: list[float]) -> np.ndarray:
    matrix = np.eye(4, dtype=np.float64)
    matrix[:3, :3] = Rotation.from_euler("xyz", rpy).as_matrix()
    matrix[:3, 3] = np.asarray(xyz, dtype=np.float64)
    return matrix


def rpy_from_matrix(matrix: np.ndarray) -> list[float]:
    return Rotation.from_matrix(np.asarray(matrix, dtype=np.float64)[:3, :3]).as_euler("xyz").astype(float).tolist()


def ik_command(label: str, matrix: np.ndarray, arm_side: str, output_dir: Path) -> list[str]:
    xyz = matrix[:3, 3].astype(float).tolist()
    rpy = rpy_from_matrix(matrix)
    output_json = output_dir / f"{label}_ik_solution_dryrun.json"
    return [
        "/usr/bin/python3",
        str(REPO_ROOT / "scripts" / "ik_joint_target.py"),
        "--arm-side",
        arm_side,
        "--x",
        f"{xyz[0]:.6f}",
        "--y",
        f"{xyz[1]:.6f}",
        "--z",
        f"{xyz[2]:.6f}",
        "--roll",
        f"{rpy[0]:.6f}",
        "--pitch",
        f"{rpy[1]:.6f}",
        "--yaw",
        f"{rpy[2]:.6f}",
        "--orientation-mode",
        "fixed",
        "--no-send",
        "--output-json",
        str(output_json),
    ]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Convert peg insertion targets into right TCP targets using T_tcp_peg."
    )
    parser.add_argument("--insertion-target-json", type=Path, required=True)
    parser.add_argument("--output", type=Path, default=Path("/tmp/openarm_tcp_targets_dryrun.json"))
    parser.add_argument("--arm-side", choices=["right", "left"], default="right")
    parser.add_argument(
        "--tcp-to-peg-xyz",
        type=float,
        nargs=3,
        default=[0.0, 0.0, 0.0],
        help="Peg target frame origin expressed in TCP frame. Default is uncalibrated identity.",
    )
    parser.add_argument(
        "--tcp-to-peg-rpy",
        type=float,
        nargs=3,
        default=[0.0, 0.0, 0.0],
        help="Peg target frame orientation expressed in TCP frame. Default is uncalibrated identity.",
    )
    parser.add_argument(
        "--calibrated-tcp-to-peg",
        action="store_true",
        help="Mark the provided T_tcp_peg as calibrated. Without this flag output is for chain checking only.",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    insertion = load_json(args.insertion_target_json)
    selected = insertion.get("selected")
    if not selected:
        raise RuntimeError(f"No selected insertion target in {args.insertion_target_json}")

    T_tcp_peg = matrix_from_xyz_rpy([float(v) for v in args.tcp_to_peg_xyz], [float(v) for v in args.tcp_to_peg_rpy])
    T_peg_tcp = invert_transform(T_tcp_peg)

    waypoint_specs = {
        "pre_insert": selected["waypoints"]["T_frame_pre_insert"],
        "insert": selected["waypoints"]["T_frame_insert"],
        "peg_target": selected["red_peg_target"]["T_frame_peg_target"],
    }
    tcp_targets: dict[str, Any] = {}
    output_dir = args.output.parent
    for label, spec in waypoint_specs.items():
        T_frame_peg = matrix_from_payload(spec)
        T_frame_tcp = T_frame_peg @ T_peg_tcp
        translation, quaternion = translation_quaternion_from_matrix(T_frame_tcp)
        tcp_targets[label] = {
            "T_frame_tcp": matrix_to_dict(T_frame_tcp),
            "translation_xyz": translation,
            "quaternion_xyzw": quaternion,
            "rpy_xyz_rad": rpy_from_matrix(T_frame_tcp),
            "ik_no_send_command": ik_command(label, T_frame_tcp, args.arm_side, output_dir),
        }

    payload = {
        "stage": "tcp_target_dryrun",
        "source_insertion_target_json": str(args.insertion_target_json),
        "target_block": insertion.get("target_block"),
        "selected_face": selected.get("face"),
        "target_frame_id": selected.get("target_frame_id", "openarm_body_link0"),
        "arm_side": args.arm_side,
        "tcp_to_peg": {
            "calibrated": bool(args.calibrated_tcp_to_peg),
            "xyz": [float(v) for v in args.tcp_to_peg_xyz],
            "rpy_xyz_rad": [float(v) for v in args.tcp_to_peg_rpy],
            "T_tcp_peg": matrix_to_dict(T_tcp_peg),
            "warning": None
            if args.calibrated_tcp_to_peg
            else "Uncalibrated identity/default T_tcp_peg. Use these TCP targets only for coordinate-chain/IK dry-run.",
        },
        "tcp_targets": tcp_targets,
        "no_robot_motion": True,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    pre = tcp_targets["pre_insert"]["translation_xyz"]
    ins = tcp_targets["insert"]["translation_xyz"]
    print(
        f"selected_face={payload['selected_face']} calibrated_tcp_to_peg={args.calibrated_tcp_to_peg} "
        f"pre_tcp={[round(float(v), 4) for v in pre]} insert_tcp={[round(float(v), 4) for v in ins]}"
    )
    print(f"saved: {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
