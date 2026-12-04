#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np


REPO_ROOT = Path(__file__).resolve().parents[1]


def load_samples(root: Path, label: str) -> list[dict]:
    samples = []
    for path in sorted((root / label).glob("*.json")):
        payload = json.loads(path.read_text(encoding="utf-8"))
        payload["_json_path"] = str(path)
        samples.append(payload)
    return samples


def summarize(samples: list[dict]) -> dict:
    if not samples:
        return {"count": 0}
    points = np.asarray([s["connector_center_px"] for s in samples], dtype=np.float64)
    depths = np.asarray([float(s.get("connector_depth_m", 0.0)) for s in samples], dtype=np.float64)
    valid_depths = depths[depths > 0.0]
    return {
        "count": len(samples),
        "pixel_mean_uv": [float(v) for v in np.mean(points, axis=0)],
        "pixel_std_uv": [float(v) for v in np.std(points, axis=0)],
        "pixel_min_uv": [float(v) for v in np.min(points, axis=0)],
        "pixel_max_uv": [float(v) for v in np.max(points, axis=0)],
        "depth_count_valid": int(valid_depths.size),
        "depth_mean_m": float(np.mean(valid_depths)) if valid_depths.size else None,
        "depth_std_m": float(np.std(valid_depths)) if valid_depths.size else None,
        "depth_min_m": float(np.min(valid_depths)) if valid_depths.size else None,
        "depth_max_m": float(np.max(valid_depths)) if valid_depths.size else None,
        "samples": [
            {
                "json": s["_json_path"],
                "point": s["connector_center_px"],
                "depth_m": s.get("connector_depth_m"),
            }
            for s in samples
        ],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Summarize manually labeled connector RGB-D dataset.")
    parser.add_argument("--root", type=Path, default=REPO_ROOT / "datasets" / "connector_keypoints")
    parser.add_argument("--output", type=Path, default=REPO_ROOT / "results" / "connector_dataset_summary.json")
    args = parser.parse_args()

    result = {
        "root": str(args.root),
        "labels": {
            label: summarize(load_samples(args.root, label))
            for label in ("red_peg", "blue_hole")
        },
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2))
    print(f"saved: {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
