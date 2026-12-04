#!/usr/bin/env python3
from __future__ import annotations

import argparse
from datetime import datetime
import json
from pathlib import Path
import sys

import yaml


REPO_ROOT = Path(__file__).resolve().parents[1]
SRC_ROOT = REPO_ROOT / "src"
if str(SRC_ROOT) not in sys.path:
    sys.path.insert(0, str(SRC_ROOT))

from alignment.pixel_tcp_calibration import fit_pixel_tcp_mapping  # noqa: E402


def parse_point(text: str) -> list[float]:
    values = [float(v.strip()) for v in text.split(",")]
    if len(values) != 2:
        raise argparse.ArgumentTypeError("Expected two comma-separated values, e.g. 12.0,-3.0")
    return values


def main() -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Fit local pixel-to-TCP mapping from manually collected samples. "
            "MVP-1 does not move the robot; collect samples from run_local_assembly_window logs first."
        )
    )
    parser.add_argument(
        "--samples-json",
        type=Path,
        default=None,
        help=(
            "JSON list of samples. Each sample needs lateral_motion_m=[d1,d2] "
            "and error_delta_px=[du,dv]. Motions are in meters in the insertion lateral frame."
        ),
    )
    parser.add_argument("--output", type=Path, default=REPO_ROOT / "config" / "local_alignment.yaml")
    parser.add_argument("--delta-mm", type=float, default=1.0)
    parser.add_argument("--max-condition-number", type=float, default=100.0)
    parser.add_argument("--mode", choices=["mock", "real"], default="mock")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--execute-real", action="store_true")
    args = parser.parse_args()

    if args.samples_json is None:
        print(
            "No samples file provided. For MVP-1, first use scripts/run_local_assembly_window.py "
            "to click connector points at known lateral offsets, then pass --samples-json.",
            file=sys.stderr,
        )
        return 2
    samples = json.loads(args.samples_json.read_text(encoding="utf-8"))
    mapping = fit_pixel_tcp_mapping(samples, max_condition_number=args.max_condition_number)
    payload = yaml.safe_load(args.output.read_text(encoding="utf-8")) if args.output.exists() else {}
    payload = payload or {}
    payload["pixel_tcp_mapping"] = {
        "valid": bool(mapping.valid),
        "calibrated_at": datetime.now().isoformat(timespec="seconds"),
        "J_px_per_m": mapping.J_px_per_m,
        "J_pinv_m_per_px": mapping.J_pinv_m_per_px,
        "calibration_samples": samples,
        "condition_number": mapping.condition_number,
        "camera_roi": payload.get("pixel_tcp_mapping", {}).get("camera_roi"),
        "pre_insert_pose_name": "right_pre_insert_pose",
    }
    args.output.write_text(yaml.safe_dump(payload, allow_unicode=True, sort_keys=False), encoding="utf-8")
    print(f"saved_mapping: {args.output}")
    print(json.dumps(payload["pixel_tcp_mapping"], ensure_ascii=False, indent=2))
    return 0 if mapping.valid else 1


if __name__ == "__main__":
    raise SystemExit(main())
