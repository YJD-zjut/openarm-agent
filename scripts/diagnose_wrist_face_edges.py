#!/usr/bin/env python3
"""Read-only image diagnostics, not robot control or annotation correction."""
import argparse
import json
from pathlib import Path

import cv2
import numpy as np


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sample", type=Path, required=True)
    parser.add_argument("--results", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    label = json.loads(args.sample.read_text())
    candidate = next(r for r in json.loads(args.results.read_text())["results"]
                     if r["sample"] == args.sample.stem)
    image = cv2.imread(str(args.sample.with_suffix(".png")))
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    channels = [gray] + list(cv2.split(image))
    maps = {}
    for name, cs in (("gray", channels[:1]), ("color_union", channels)):
        edge = np.zeros(gray.shape, np.uint8)
        for c in cs:
            edge |= cv2.Canny(cv2.GaussianBlur(c, (3, 3), 0), 8, 24)
        maps[name] = cv2.distanceTransform(255-edge, cv2.DIST_L2, 3)
    polygons = {"human": np.asarray(label["manual_polygon_px"], np.float32),
                "detected": np.asarray(candidate["polygon_px"], np.float32)}
    report = {"sample": str(args.sample), "results": str(args.results),
              "note": "No relabeling; human clicks are retained, not assumed metrologically exact.",
              "corner_displacement_detected_minus_human_px":
                  (polygons["detected"]-polygons["human"]).tolist(), "edges": {}}
    for name, polygon in polygons.items():
        report["edges"][name] = []
        for i in range(4):
            a, b = polygon[i], polygon[(i+1) % 4]
            t = np.linspace(.05, .95, 100, dtype=np.float32)[:, None]
            samples = a*(1-t)+b*t
            row = {"side": ["top", "right", "bottom", "left"][i]}
            for mode, distance in maps.items():
                values = cv2.remap(distance, samples[:, :1], samples[:, 1:], cv2.INTER_LINEAR)
                row[mode] = {"mean_distance_px": float(values.mean()),
                             "support_within_2px": float((values <= 2).mean())}
            report["edges"][name].append(row)
    args.output.mkdir(parents=True, exist_ok=False)
    (args.output / "diagnostic.json").write_text(json.dumps(report, indent=2))
    # Nearest-neighbour enlargement preserves original pixels for boundary inspection.
    all_points = np.concatenate(list(polygons.values()))
    lo = np.maximum(np.floor(all_points.min(axis=0)-20).astype(int), 0)
    hi = np.minimum(np.ceil(all_points.max(axis=0)+20).astype(int), image.shape[1::-1])
    crop = image[lo[1]:hi[1], lo[0]:hi[0]]
    cv2.imwrite(str(args.output / "raw_crop_3x.png"), cv2.resize(crop, None, fx=3, fy=3, interpolation=cv2.INTER_NEAREST))
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
