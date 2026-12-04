#!/usr/bin/env python3
from __future__ import annotations

import argparse
import os
import sys
from datetime import datetime, timezone
from pathlib import Path


def sanitize_python_path() -> None:
    blocked_markers = (
        "/home/yjd/openarm_ws/.pydeps",
    )
    sys.path[:] = [
        entry for entry in sys.path if not any(marker in (entry or "") for marker in blocked_markers)
    ]
    pythonpath = os.environ.get("PYTHONPATH", "")
    if pythonpath:
        filtered = [
            entry
            for entry in pythonpath.split(":")
            if entry and not any(marker in entry for marker in blocked_markers)
        ]
        os.environ["PYTHONPATH"] = ":".join(filtered)


sanitize_python_path()

import yaml

REPO_ROOT = Path(__file__).resolve().parents[1]
SRC_ROOT = REPO_ROOT / "src"
if str(SRC_ROOT) not in sys.path:
    sys.path.insert(0, str(SRC_ROOT))

from calibration.eye_in_hand_calibrator import EyeInHandCalibrator


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Solve wrist eye-in-hand calibration from a collected session.")
    parser.add_argument("--input", required=True, help="Session directory containing samples.jsonl and metadata.yaml")
    parser.add_argument("--output", required=True, help="Output eye-in-hand calibration YAML path")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    calibrator = EyeInHandCalibrator()
    metadata, samples = calibrator.load_session(Path(args.input))
    if len(samples) < 4:
        raise SystemExit("Need at least 4 samples to solve calibration.")

    metadata.setdefault("runtime", {})
    metadata["runtime"]["solved_at"] = datetime.now(timezone.utc).isoformat()
    result = calibrator.solve(samples)
    calibrator.save_result(Path(args.output), metadata, result)

    summary = {
        "output": str(Path(args.output).resolve()),
        "num_samples_used": result.num_samples_used,
        "mean_translation_error_m": result.mean_translation_error_m,
        "mean_rotation_error_deg": result.mean_rotation_error_deg,
        "max_translation_error_m": result.max_translation_error_m,
        "max_rotation_error_deg": result.max_rotation_error_deg,
        "T_ee_camera_translation": result.T_ee_camera[:3, 3].round(6).tolist(),
    }
    print(yaml.safe_dump(summary, allow_unicode=True, sort_keys=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
