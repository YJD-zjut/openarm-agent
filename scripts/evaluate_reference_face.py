#!/usr/bin/env python3
"""Offline evaluation only; preserves input images and human annotations."""
import argparse
import hashlib
import json
from pathlib import Path
import sys

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from perception.reference_face_detector import detect_reference_face


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reference", type=Path, required=True)
    parser.add_argument("--samples", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--edge-mode", choices=["gray", "color", "gray_then_color", "per_edge"], default="gray")
    parser.add_argument("--dataset-role", choices=["development", "independent"], default="development")
    args = parser.parse_args()
    reference = json.loads(args.reference.read_text())["top_face_polygon_px"]
    args.output.mkdir(parents=True, exist_ok=False)
    rows = []
    for path in sorted(args.samples.glob("sample_*.json")):
        label = json.loads(path.read_text())
        raw = cv2.imread(str(path.with_suffix(".png")))
        if raw is None:
            raise ValueError(f"Missing image: {path}")
        display = raw.copy()
        manual = np.asarray(label["manual_polygon_px"], np.float32)
        cv2.polylines(display, [manual.astype(np.int32)], True, (0, 255, 0), 2)
        row = {"sample": path.stem, "label_sha256": hashlib.sha256(path.read_bytes()).hexdigest()}
        try:
            result = detect_reference_face(raw, reference, edge_mode=args.edge_mode)
            error = float(np.linalg.norm(result.center_px - label["manual_center_px"]))
            variants = [np.roll(p, i, axis=0) for p in (manual, manual[::-1]) for i in range(4)]
            corner_error = min(float(np.sqrt(np.mean(np.sum((result.polygon_px - p)**2, axis=1))))
                               for p in variants)
            row.update(detected=True, center_error_px=error, corner_rmse_px=corner_error,
                       polygon_px=result.polygon_px.tolist(), center_px=result.center_px.tolist(),
                       mean_edge_distance_px=result.mean_edge_distance_px, red_fraction=result.red_fraction,
                       edge_distances_px=result.edge_distances_px, edge_support_fractions=result.edge_support_fractions,
                       edge_mode_used=result.edge_mode_used, reliable_edges=result.reliable_edges)
            cv2.polylines(display, [np.round(result.polygon_px).astype(np.int32)], True, (255, 255, 0), 1)
            cv2.drawMarker(display, tuple(np.round(result.center_px).astype(int)), (255, 255, 0))
        except ValueError as exc:
            row.update(detected=False, reason=str(exc))
        cv2.putText(display, "Green: human | Cyan: candidate (OFFLINE)", (8, 465), 0, .45, (255, 255, 255), 1)
        if not cv2.imwrite(str(args.output / f"{path.stem}_overlay.png"), display):
            raise IOError("Overlay save failed")
        print(json.dumps(row), flush=True)
        rows.append(row)
    report = {"edge_mode": args.edge_mode,
              "detector_sha256": hashlib.sha256((Path(__file__).resolve().parents[1] / "src/perception/reference_face_detector.py").read_bytes()).hexdigest(),
              "reference": str(args.reference), "reference_sha256": hashlib.sha256(args.reference.read_bytes()).hexdigest(),
              "dataset_role": args.dataset_role, "automatic_motion_authorized": False,
              "results": rows}
    errors = [r["center_error_px"] for r in rows if r["detected"]]
    report["summary"] = {"samples": len(rows), "detected": len(errors),
                         "failure_rate": (len(rows)-len(errors))/len(rows) if rows else None,
                         "mean_center_error_px": float(np.mean(errors)) if errors else None,
                         "max_center_error_px": max(errors) if errors else None}
    (args.output / "results.json").write_text(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
