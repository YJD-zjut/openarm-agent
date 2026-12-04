#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

import numpy as np

REPO_ROOT = Path(__file__).resolve().parents[1]
SRC_ROOT = REPO_ROOT / "src"
if str(SRC_ROOT) not in sys.path:
    sys.path.insert(0, str(SRC_ROOT))

from perception.cad_pose_backend import CadPoseResult, RGBDMaskPoseInput  # noqa: E402


def rotation_angle_deg(R_a: np.ndarray, R_b: np.ndarray) -> float:
    delta = R_a.T @ R_b
    c = float((np.trace(delta) - 1.0) * 0.5)
    return float(np.degrees(np.arccos(max(-1.0, min(1.0, c)))))


def summarize(transforms: list[np.ndarray]) -> dict:
    centers = np.asarray([T[:3, 3] for T in transforms], dtype=np.float64)
    peg_local = np.asarray([0.0, 0.0, 0.014, 1.0], dtype=np.float64)
    peg_tips = np.asarray([(T @ peg_local)[:3] for T in transforms], dtype=np.float64)
    angles = [rotation_angle_deg(transforms[0][:3, :3], T[:3, :3]) for T in transforms]
    return {
        "num_runs": len(transforms),
        "center_mean_m": centers.mean(axis=0).tolist(),
        "center_std_mm": (centers.std(axis=0) * 1000.0).tolist(),
        "center_max_pairwise_mm": max(float(np.linalg.norm(a - b) * 1000.0) for a in centers for b in centers),
        "peg_tip_mean_m": peg_tips.mean(axis=0).tolist(),
        "peg_tip_std_mm": (peg_tips.std(axis=0) * 1000.0).tolist(),
        "peg_tip_max_pairwise_mm": max(float(np.linalg.norm(a - b) * 1000.0) for a in peg_tips for b in peg_tips),
        "rotation_angle_vs_first_deg": angles,
        "rotation_max_vs_first_deg": max(angles),
    }


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run FoundationPose repeatedly on one package and summarize pose stability.")
    parser.add_argument("--package-json", type=Path, required=True)
    parser.add_argument("--num-runs", type=int, default=3)
    parser.add_argument("--image", default="wenbowen123/foundationpose")
    parser.add_argument("--foundationpose-root", type=Path, default=Path("/tmp/FoundationPose"))
    parser.add_argument("--output", type=Path, default=None)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    package = RGBDMaskPoseInput.from_dict(json.loads(args.package_json.read_text(encoding="utf-8")))
    scene_dir = args.package_json.parent / "foundationpose_scene"
    mesh_file = scene_dir / Path(package.mesh_path).name
    if not mesh_file.exists():
        mesh_file = package.mesh_path

    transforms = []
    rows = []
    for idx in range(1, args.num_runs + 1):
        debug_dir = scene_dir / f"debug_repeat_{idx}"
        command = [
            "sg",
            "docker",
            "-c",
            (
                "docker run --rm --gpus all "
                f"-v {args.foundationpose_root}:/workspace/FoundationPose "
                "-v /tmp/openarm_cad_pose_input:/tmp/openarm_cad_pose_input "
                "-w /workspace/FoundationPose "
                f"{args.image} bash -lc "
                "'source /opt/conda/etc/profile.d/conda.sh && conda activate my && "
                f"python run_demo.py --mesh_file {mesh_file} --test_scene_dir {scene_dir} "
                f"--debug_dir {debug_dir} --debug 0'"
            ),
        ]
        result = subprocess.run(command, cwd=REPO_ROOT, text=True, capture_output=True, check=False)
        if result.returncode != 0:
            print(result.stdout)
            print(result.stderr, file=sys.stderr)
            raise RuntimeError(f"FoundationPose repeat {idx} failed with returncode {result.returncode}")
        pose_txt = debug_dir / "ob_in_cam" / "000000.txt"
        transform = np.loadtxt(pose_txt, dtype=np.float64).reshape(4, 4)
        transforms.append(transform)
        standardized = CadPoseResult.from_transform(
            block=package.block,
            frame_id=package.frame_id,
            backend="foundationpose_external",
            T_camera_block=transform,
            quality={"external_result_path": str(pose_txt), "input_package_json": str(args.package_json)},
        )
        standard_path = debug_dir / "foundationpose_result_standardized.json"
        standardized.write_json(standard_path)
        rows.append({"run": idx, "pose_txt": str(pose_txt), "standardized_json": str(standard_path)})

    payload = {
        "package_json": str(args.package_json),
        "scene_dir": str(scene_dir),
        "rows": rows,
        "summary": summarize(transforms),
    }
    output = args.output or scene_dir / "foundationpose_repeat_summary.json"
    output.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    print(f"saved: {output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
