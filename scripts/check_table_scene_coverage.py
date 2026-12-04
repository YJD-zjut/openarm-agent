#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
from pathlib import Path


def check_observed_table_coverage(diagnostic: dict, *, x_min: float, x_max: float,
                                  y_min: float, y_max: float, top_z: float,
                                  margin_m: float) -> dict:
    frames = diagnostic.get("frames", [])
    qualified = [frame for frame in frames
                 if frame.get("inlier_fraction", 0.) >= .8 and frame.get("rms_m", float("inf")) <= .005
                 and "observed_table_xyz_p01" in frame and "observed_table_xyz_p99" in frame]
    if len(qualified) < max(3, int(.6 * len(frames) + .999999)):
        return {"status": "insufficient_data", "qualified_frames": len(qualified),
                "total_frames": len(frames), "scope": "observed_roi_only"}

    observed_min = [min(frame["observed_table_xyz_p01"][axis] for frame in qualified)
                    for axis in range(3)]
    observed_max = [max(frame["observed_table_xyz_p99"][axis] for frame in qualified)
                    for axis in range(3)]
    violations = []
    if observed_min[0] < x_min or observed_max[0] > x_max:
        violations.append("x_extent")
    if observed_min[1] < y_min or observed_max[1] > y_max:
        violations.append("y_extent")
    if observed_max[2] + margin_m > top_z:
        violations.append("table_top_clearance")
    return {
        "status": "observed_table_outside_scene" if violations else "observed_roi_not_disproved",
        "scope": "observed_roi_only",
        "qualified_frames": len(qualified),
        "total_frames": len(frames),
        "observed_xyz_p01_min_m": observed_min,
        "observed_xyz_p99_max_m": observed_max,
        "scene_bounds_m": {"x": [x_min, x_max], "y": [y_min, y_max], "top_z": top_z},
        "margin_m": margin_m,
        "required_top_z_at_least_m": observed_max[2] + margin_m,
        "violations": violations,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Check observed D415 tabletop against a MoveIt box; no robot commands")
    parser.add_argument("--diagnostic", required=True, type=Path)
    parser.add_argument("--x-min", required=True, type=float)
    parser.add_argument("--x-max", required=True, type=float)
    parser.add_argument("--y-min", required=True, type=float)
    parser.add_argument("--y-max", required=True, type=float)
    parser.add_argument("--top-z", required=True, type=float)
    parser.add_argument("--margin-m", type=float, default=.02)
    args = parser.parse_args()
    if args.x_min >= args.x_max or args.y_min >= args.y_max or args.margin_m < 0:
        parser.error("invalid scene bounds or margin")
    payload = json.loads(args.diagnostic.read_text(encoding="utf-8"))
    result = check_observed_table_coverage(
        payload, x_min=args.x_min, x_max=args.x_max, y_min=args.y_min,
        y_max=args.y_max, top_z=args.top_z, margin_m=args.margin_m)
    print(json.dumps(result, indent=2))
    return 1 if result["status"] != "observed_roi_not_disproved" else 0


if __name__ == "__main__":
    raise SystemExit(main())
