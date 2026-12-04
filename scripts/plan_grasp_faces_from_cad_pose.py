#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
import yaml

REPO_ROOT = Path(__file__).resolve().parents[1]
SRC_ROOT = REPO_ROOT / "src"
if str(SRC_ROOT) not in sys.path:
    sys.path.insert(0, str(SRC_ROOT))

from skills.grasp_face_selector import select_grasp_faces  # noqa: E402


def load_yaml(path: Path) -> dict:
    return yaml.safe_load(path.read_text(encoding="utf-8")) or {}


def matrix_from_payload(payload: dict | list) -> np.ndarray:
    if isinstance(payload, list):
        return np.asarray(payload, dtype=np.float64)
    matrix = payload.get("matrix")
    if matrix is None:
        raise KeyError("Expected transform payload with matrix field")
    return np.asarray(matrix, dtype=np.float64)


def resolve_eye_to_hand_config(calibration_config: Path) -> dict:
    calibration_cfg = load_yaml(calibration_config)
    calibration_file = calibration_cfg.get("eye_to_hand", {}).get("calibration_file")
    if calibration_file:
        path = Path(calibration_file)
        if not path.is_absolute():
            path = REPO_ROOT / path
        return load_yaml(path)
    return load_yaml(REPO_ROOT / "config" / "calibration" / "chest_d415_eye_to_hand.yaml")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Plan block grasp faces from a standardized FoundationPose/CAD pose result."
    )
    parser.add_argument("--pose-json", type=Path, required=True)
    parser.add_argument("--block-id", default=None)
    parser.add_argument("--arm", choices=["left", "right"], required=True)
    parser.add_argument("--avoid-connectors", nargs="*", default=[])
    parser.add_argument("--calibration-config", type=Path, default=REPO_ROOT / "config" / "calibration.yaml")
    parser.add_argument("--top-k", type=int, default=5)
    parser.add_argument("--output", type=Path, default=None)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    pose = json.loads(args.pose_json.read_text(encoding="utf-8"))
    eye_cfg = resolve_eye_to_hand_config(args.calibration_config)
    T_base_camera = matrix_from_payload(eye_cfg["calibration"]["T_base_camera"])
    T_camera_block = np.asarray(pose["T_camera_block"], dtype=np.float64)
    if T_camera_block.shape != (4, 4):
        raise ValueError(f"Expected 4x4 T_camera_block, got {T_camera_block.shape}")
    T_base_block = T_base_camera @ T_camera_block

    block_id = args.block_id or str(pose.get("block", "block"))
    candidates = select_grasp_faces(
        block_id=block_id,
        T_world_block=T_base_block,
        avoid_connectors=list(args.avoid_connectors),
        arm=args.arm,
    )[: max(1, args.top_k)]
    payload = {
        "pose_json": str(args.pose_json),
        "source_frame": pose.get("frame_id", "camera_color_optical_frame"),
        "target_frame": eye_cfg.get("calibration", {}).get("robot_base_frame", "openarm_body_link0"),
        "block_id": block_id,
        "arm": args.arm,
        "avoid_connectors": list(args.avoid_connectors),
        "T_base_block": T_base_block.round(12).tolist(),
        "center_base_xyz": [float(v) for v in T_base_block[:3, 3]],
        "candidates": [candidate.to_dict() for candidate in candidates],
    }
    text = json.dumps(payload, ensure_ascii=False, indent=2)
    if args.output is not None:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(text + "\n", encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
