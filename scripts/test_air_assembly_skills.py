#!/usr/bin/env python3
from __future__ import annotations

import argparse
import sys
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[1]
SRC_ROOT = REPO_ROOT / "src"
if str(SRC_ROOT) not in sys.path:
    sys.path.insert(0, str(SRC_ROOT))

from executors.scripted_air_assembly_executor import (  # noqa: E402
    ScriptedAirAlignInsertExecutor,
    ScriptedAirFixtureMoveExecutor,
    ScriptedAirPreInsertMoveExecutor,
)


def build_runtime(mode: str, execute_real: bool) -> dict:
    dry_run = not (mode == "real" and execute_real)
    return {
        "mode": mode,
        "dry_run": dry_run,
        "dual_arm_config": {
            "arms": {
                "active_manipulation_arm": "right",
                "stabilization_arm": "left",
            }
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Run one air-bimanual assembly executor skill.")
    parser.add_argument(
        "--skill",
        choices=["move_target_to_fixture", "move_source_to_pre_insert", "align_and_insert"],
        required=True,
    )
    parser.add_argument("--mode", choices=["mock", "real"], default="mock")
    parser.add_argument("--execute-real", action="store_true")
    args = parser.parse_args()

    runtime = build_runtime(args.mode, args.execute_real)
    if args.skill == "move_target_to_fixture":
        executor = ScriptedAirFixtureMoveExecutor(REPO_ROOT)
        result = executor.execute(
            runtime,
            args.skill,
            {"arm": "left", "target_block": "blue_block"},
        )
    elif args.skill == "move_source_to_pre_insert":
        executor = ScriptedAirPreInsertMoveExecutor(REPO_ROOT)
        result = executor.execute(
            runtime,
            args.skill,
            {"arm": "right", "source_block": "red_block", "target_block": "blue_block"},
        )
    else:
        executor = ScriptedAirAlignInsertExecutor(REPO_ROOT)
        result = executor.execute(
            runtime,
            args.skill,
            {
                "arm": "right",
                "fixture_arm": "left",
                "source_block": "red_block",
                "target_block": "blue_block",
            },
        )

    control_result = result.get("control_result") or {}
    print(control_result)
    return 0 if control_result.get("success", False) else 1


if __name__ == "__main__":
    raise SystemExit(main())
