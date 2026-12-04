#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import shlex
import subprocess
import sys
from pathlib import Path

import yaml


REPO_ROOT = Path(__file__).resolve().parents[1]
ESTIMATE_SCRIPT = REPO_ROOT / "scripts" / "estimate_block_pointcloud.py"
TEMPLATE_GRASP_SCRIPT = REPO_ROOT / "scripts" / "run_template_grasp.py"
ACTIVATE = Path("/home/yjd/openarm_ws/scripts/activate_openarm_ws.sh")
DEFAULT_CONFIG = REPO_ROOT / "config" / "pointcloud_grasp.yaml"
DEFAULT_RAW_OUTPUT = Path("/tmp/openarm_block_pointcloud_gate.json")


def load_yaml(path: Path) -> dict:
    return yaml.safe_load(path.read_text(encoding="utf-8")) or {}


def run_estimator(args: argparse.Namespace) -> dict:
    output = Path(args.raw_output)
    cmd = [
        sys.executable,
        str(ESTIMATE_SCRIPT),
        "--block",
        args.block,
        "--num-frames",
        str(args.num_frames),
        "--samples",
        str(args.samples),
        "--sample-period",
        str(args.sample_period),
        "--output",
        str(output),
    ]
    subprocess.run(cmd, check=True, cwd=REPO_ROOT)
    return json.loads(output.read_text(encoding="utf-8"))


def run_template_grasp(start_from_current: bool) -> None:
    parts = ["/usr/bin/python3", str(TEMPLATE_GRASP_SCRIPT), "--execute-real"]
    if start_from_current:
        parts.append("--start-from-current")
    shell_cmd = f"source {shlex.quote(str(ACTIVATE))} >/dev/null && " + " ".join(
        shlex.quote(p) for p in parts
    )
    subprocess.run(["bash", "-lc", shell_cmd], check=True, cwd=REPO_ROOT)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Point-cloud-gated template grasp. Estimate 3D block center, then execute the validated template only if the block is in the calibrated grasp window."
    )
    parser.add_argument("--block", default="red_block")
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--num-frames", type=int, default=8)
    parser.add_argument("--samples", type=int, default=5)
    parser.add_argument("--sample-period", type=float, default=0.20)
    parser.add_argument("--raw-output", type=Path, default=DEFAULT_RAW_OUTPUT)
    parser.add_argument("--tol-x", type=float, default=None)
    parser.add_argument("--tol-y", type=float, default=None)
    parser.add_argument("--tol-z", type=float, default=None)
    parser.add_argument("--execute-real", action="store_true")
    parser.add_argument("--start-from-current", action="store_true")
    parser.add_argument("--manual-confirm", action=argparse.BooleanOptionalAction, default=True)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    if not args.config.exists():
        print(
            f"Missing pointcloud grasp config: {args.config}. Run calibrate_pointcloud_grasp_center.py first.",
            file=sys.stderr,
        )
        return 2

    cfg = load_yaml(args.config).get("pointcloud_grasp") or {}
    target = cfg.get("center_base_xyz")
    if target is None or len(target) != 3:
        print(f"Invalid pointcloud grasp config: {args.config}", file=sys.stderr)
        return 2

    tolerance = list(cfg.get("tolerance_xyz_m") or [0.010, 0.010, 0.020])
    if args.tol_x is not None:
        tolerance[0] = args.tol_x
    if args.tol_y is not None:
        tolerance[1] = args.tol_y
    if args.tol_z is not None:
        tolerance[2] = args.tol_z

    payload = run_estimator(args)
    summary = payload.get("summary") or {}
    center = summary.get("center_median_xyz")
    std = summary.get("center_std_xyz")
    if center is None or len(center) != 3:
        print("Estimator output has no summary.center_median_xyz", file=sys.stderr)
        return 1

    delta = [float(center[i]) - float(target[i]) for i in range(3)]
    inside_axes = [abs(delta[i]) <= float(tolerance[i]) for i in range(3)]
    gate = {
        "block": args.block,
        "center_xyz": [round(float(v), 5) for v in center],
        "target_xyz": [round(float(v), 5) for v in target],
        "delta_cm": [round(v * 100.0, 2) for v in delta],
        "tolerance_cm": [round(float(v) * 100.0, 2) for v in tolerance],
        "std_mm": [round(float(v) * 1000.0, 2) for v in (std or [0.0, 0.0, 0.0])],
        "inside": all(inside_axes),
    }
    print("pointcloud gate:", json.dumps(gate, ensure_ascii=False))
    if not gate["inside"]:
        print("Block is outside the calibrated 3D grasp window. Move the block, then rerun.")
        return 1

    if not args.execute_real:
        print("Pointcloud gate passed. Add --execute-real to run the grasp template.")
        return 0

    if args.manual_confirm:
        answer = input("Pointcloud gate passed. Execute template grasp? [y/N]: ").strip().lower()
        if answer not in {"y", "yes"}:
            print("Manual confirmation rejected.")
            return 1

    run_template_grasp(start_from_current=args.start_from_current)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
