#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[1]
SRC_ROOT = REPO_ROOT / "src"
if str(SRC_ROOT) not in sys.path:
    sys.path.insert(0, str(SRC_ROOT))

from perception.block_connectors import choose_target_hole_for_source_peg  # noqa: E402


def load_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def connector_candidates(payload: dict) -> dict:
    if "connector_candidates_camera" in payload:
        return payload["connector_candidates_camera"]
    legacy = payload.get("connector_poses_camera", {})
    peg = legacy.get("peg_top")
    holes = legacy.get("holes", {})
    if not peg or not holes:
        raise ValueError("ICP JSON does not contain connector candidates or legacy connector poses")
    return {
        "peg": {
            "name": "peg_top",
            "type": "peg",
            "face": "+z",
            "center_xyz": peg["center_camera_xyz"],
            "tip_xyz": peg["tip_camera_xyz"],
            "axis_xyz": peg["axis_camera"],
            "diameter_m": peg["diameter_m"],
            "height_m": peg["height_m"],
        },
        "holes": {
            face: {
                "name": f"hole_{face}",
                "type": "hole",
                "face": face,
                "center_xyz": hole["mouth_center_camera_xyz"],
                "axis_xyz": hole["axis_camera"],
                "diameter_m": hole["diameter_m"],
                "approximate_depth_m": hole["approximate_depth_m"],
            }
            for face, hole in holes.items()
        },
    }


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Select a peg-hole connector pair from two CAD-ICP pose results.")
    parser.add_argument("--source-json", type=Path, required=True, help="CAD-ICP JSON for the source/red peg block")
    parser.add_argument("--target-json", type=Path, required=True, help="CAD-ICP JSON for the target/blue hole block")
    parser.add_argument("--output", type=Path, default=REPO_ROOT / "results" / "selected_connector_pair.json")
    parser.add_argument("--min-facing-score", type=float, default=0.15)
    parser.add_argument("--min-axis-opposition", type=float, default=-0.35)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    source = load_json(args.source_json)
    target = load_json(args.target_json)
    selection = choose_target_hole_for_source_peg(
        connector_candidates(source),
        connector_candidates(target),
        min_facing_score=args.min_facing_score,
        min_axis_opposition=args.min_axis_opposition,
    )
    payload = {
        "stage": "connector_pair_selection",
        "frame_id": source.get("frame_id", "camera_color_optical_frame"),
        "source_json": str(args.source_json),
        "target_json": str(args.target_json),
        "source_block": source.get("block"),
        "target_block": target.get("block"),
        "selection": selection,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    selected = selection.get("selected_target_hole")
    if selected:
        print(
            "selected "
            f"face={selected['face']} eligible={selected['eligible']} "
            f"score={selected['score']:.3f} facing={selected['facing_score']:.3f} "
            f"axis_dot={selected['axis_opposition']:.3f} "
            f"distance={selected['peg_tip_to_hole_center_distance_m'] * 1000.0:.1f}mm"
        )
    print(f"saved: {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
