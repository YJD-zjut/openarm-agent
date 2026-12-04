#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np

REPO_ROOT = Path(__file__).resolve().parents[1]
SRC_ROOT = REPO_ROOT / "src"
if str(SRC_ROOT) not in sys.path:
    sys.path.insert(0, str(SRC_ROOT))

from skills.grasp_face_selector import select_grasp_faces


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Plan grasp faces for the first B+C connector assembly step.")
    parser.add_argument("--top-k", type=int, default=4)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    T_world_block = np.eye(4, dtype=np.float64)
    plans = {
        "target_B_left_arm": [
            candidate.to_dict()
            for candidate in select_grasp_faces(
                block_id="B",
                T_world_block=T_world_block,
                avoid_connectors=["peg"],
                arm="left",
            )[: args.top_k]
        ],
        "source_C_right_arm": [
            candidate.to_dict()
            for candidate in select_grasp_faces(
                block_id="C",
                T_world_block=T_world_block,
                avoid_connectors=["bottom_hole"],
                arm="right",
            )[: args.top_k]
        ],
    }
    print(json.dumps(plans, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
