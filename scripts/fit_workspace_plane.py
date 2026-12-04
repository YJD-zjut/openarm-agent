#!/usr/bin/env python3
from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
import yaml

REPO_ROOT = Path(__file__).resolve().parents[1]


def load_yaml(path: Path) -> dict:
    return yaml.safe_load(path.read_text(encoding="utf-8")) or {}


def save_yaml(path: Path, payload: dict) -> None:
    path.write_text(yaml.safe_dump(payload, allow_unicode=True, sort_keys=False), encoding="utf-8")


def fit_plane(points: np.ndarray) -> tuple[np.ndarray, float, np.ndarray, float]:
    centroid = points.mean(axis=0)
    centered = points - centroid
    _, _, vh = np.linalg.svd(centered, full_matrices=False)
    normal = vh[-1]
    if normal[2] < 0.0:
        normal = -normal
    normal = normal / np.linalg.norm(normal)
    offset_d = -float(np.dot(normal, centroid))
    residuals = centered @ normal
    rms = float(np.sqrt(np.mean(np.square(residuals))))
    return normal, offset_d, centroid, rms


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Fit a workspace plane from measured base-frame 3D points.")
    parser.add_argument(
        "--config",
        default=str(REPO_ROOT / "config" / "calibration.yaml"),
        help="Path to calibration.yaml to update.",
    )
    parser.add_argument(
        "--point",
        nargs=3,
        action="append",
        metavar=("X", "Y", "Z"),
        required=True,
        help="A base-frame 3D point on the tabletop, in meters. Repeat this flag for every point.",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    config_path = Path(args.config)
    payload = load_yaml(config_path)
    points = np.asarray([[float(v) for v in triplet] for triplet in args.point], dtype=np.float64)
    if len(points) < 3:
        raise SystemExit("Need at least 3 tabletop points to fit a plane.")

    normal, offset_d, centroid, rms = fit_plane(points)

    payload.setdefault("eye_to_hand", {})
    payload["eye_to_hand"]["workspace_plane"] = {
        "enabled": True,
        "normal": [float(v) for v in normal.tolist()],
        "offset_d": float(offset_d),
        "source": "fit_workspace_plane.py",
        "num_points": int(len(points)),
        "rms_error_m": float(rms),
        "centroid": [float(v) for v in centroid.tolist()],
    }
    payload["eye_to_hand"]["workspace_plane_z_m"] = float(centroid[2])
    save_yaml(config_path, payload)

    summary = {
        "config": str(config_path.resolve()),
        "num_points": int(len(points)),
        "normal": [float(v) for v in normal.tolist()],
        "offset_d": float(offset_d),
        "centroid": [float(v) for v in centroid.tolist()],
        "rms_error_m": float(rms),
    }
    print(yaml.safe_dump(summary, allow_unicode=True, sort_keys=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
