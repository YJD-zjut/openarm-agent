#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path

import cv2
import numpy as np

REPO_ROOT = Path(__file__).resolve().parents[1]
SRC_ROOT = REPO_ROOT / "src"
if str(SRC_ROOT) not in sys.path:
    sys.path.insert(0, str(SRC_ROOT))

from perception.cad_pose_backend import RGBDMaskPoseInput  # noqa: E402


def camera_matrix(intrinsics: dict) -> np.ndarray:
    fx = float(intrinsics["fx"])
    fy = float(intrinsics["fy"])
    cx = float(intrinsics.get("cx", intrinsics.get("ppx")))
    cy = float(intrinsics.get("cy", intrinsics.get("ppy")))
    return np.asarray([[fx, 0.0, cx], [0.0, fy, cy], [0.0, 0.0, 1.0]], dtype=np.float64)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Export a captured CAD pose package to FoundationPose demo scene format.")
    parser.add_argument("--package-json", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, default=None)
    parser.add_argument("--copy-mesh", action="store_true")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    package = RGBDMaskPoseInput.from_dict(json.loads(args.package_json.read_text(encoding="utf-8")))
    output_dir = args.output_dir or args.package_json.parent / "foundationpose_scene"
    output_dir.mkdir(parents=True, exist_ok=True)
    for name in ["rgb", "depth", "masks"]:
        (output_dir / name).mkdir(exist_ok=True)

    rgb = cv2.imread(str(package.rgb_path), cv2.IMREAD_COLOR)
    if rgb is None:
        raise RuntimeError(f"Failed to read RGB image: {package.rgb_path}")
    depth = np.load(package.depth_path)
    mask = cv2.imread(str(package.mask_path), cv2.IMREAD_GRAYSCALE)
    if mask is None:
        raise RuntimeError(f"Failed to read mask: {package.mask_path}")

    cv2.imwrite(str(output_dir / "rgb" / "000000.png"), rgb)
    cv2.imwrite(str(output_dir / "depth" / "000000.png"), depth.astype(np.uint16))
    cv2.imwrite(str(output_dir / "masks" / "000000.png"), (mask > 0).astype(np.uint8) * 255)
    np.savetxt(output_dir / "cam_K.txt", camera_matrix(package.intrinsics).reshape(-1), fmt="%.10f")

    mesh_path = package.mesh_path
    if args.copy_mesh:
        mesh_dst = output_dir / Path(package.mesh_path).name
        shutil.copy2(package.mesh_path, mesh_dst)
        mesh_path = mesh_dst

    command = {
        "foundationpose_command": [
            "python",
            "run_demo.py",
            "--mesh_file",
            str(mesh_path),
            "--test_scene_dir",
            str(output_dir),
            "--debug_dir",
            str(output_dir / "debug"),
        ],
        "expected_pose_output": str(output_dir / "debug" / "ob_in_cam" / "000000.txt"),
        "import_command_after_run": [
            str(REPO_ROOT / "scripts" / "import_external_cad_pose_result.py"),
            "--package-json",
            str(args.package_json),
            "--external-result-txt",
            str(output_dir / "debug" / "ob_in_cam" / "000000.txt"),
            "--backend",
            "foundationpose_external",
        ],
    }
    (output_dir / "openarm_foundationpose_command.json").write_text(
        json.dumps(command, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps({"scene_dir": str(output_dir), "mesh_file": str(mesh_path), **command}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
