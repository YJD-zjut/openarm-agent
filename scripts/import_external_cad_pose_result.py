#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np

REPO_ROOT = Path(__file__).resolve().parents[1]
SRC_ROOT = REPO_ROOT / "src"
if str(SRC_ROOT) not in sys.path:
    sys.path.insert(0, str(SRC_ROOT))

from perception.cad_pose_backend import CadPoseResult, RGBDMaskPoseInput  # noqa: E402


def load_transform(payload: dict) -> np.ndarray:
    if "T_camera_block" in payload:
        transform = np.asarray(payload["T_camera_block"], dtype=np.float64)
    elif "pose" in payload and "T_camera_block" in payload["pose"]:
        transform = np.asarray(payload["pose"]["T_camera_block"], dtype=np.float64)
    else:
        raise KeyError("External result must contain T_camera_block")
    if transform.shape != (4, 4):
        raise ValueError(f"Expected 4x4 T_camera_block, got {transform.shape}")
    return transform


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Convert an external CAD pose result into the project pose schema.")
    parser.add_argument("--package-json", type=Path, required=True)
    parser.add_argument("--external-result-json", type=Path, default=None)
    parser.add_argument("--external-result-txt", type=Path, default=None, help="FoundationPose ob_in_cam txt containing 16 matrix values.")
    parser.add_argument("--backend", default="foundationpose_external")
    parser.add_argument("--output", type=Path, default=Path("/tmp/openarm_cad_pose_result_standardized.json"))
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    if (args.external_result_json is None) == (args.external_result_txt is None):
        raise ValueError("Provide exactly one of --external-result-json or --external-result-txt")
    package = RGBDMaskPoseInput.from_dict(json.loads(args.package_json.read_text(encoding="utf-8")))
    if args.external_result_json is not None:
        external = json.loads(args.external_result_json.read_text(encoding="utf-8"))
        transform = load_transform(external)
        confidence = external.get("confidence")
        source_path = args.external_result_json
    else:
        transform = np.loadtxt(args.external_result_txt, dtype=np.float64).reshape(4, 4)
        confidence = None
        source_path = args.external_result_txt
    result = CadPoseResult.from_transform(
        block=package.block,
        frame_id=package.frame_id,
        backend=args.backend,
        T_camera_block=transform,
        confidence=None if confidence is None else float(confidence),
        quality={
            "external_result_path": str(source_path),
            "input_package_json": str(args.package_json),
        },
    )
    result.write_json(args.output)
    print(json.dumps(result.to_dict(), ensure_ascii=False, indent=2))
    print(f"saved: {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
