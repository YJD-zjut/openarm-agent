#!/usr/bin/env python3
from __future__ import annotations

import argparse
from datetime import datetime
import json
import sys
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[1]
SRC_ROOT = REPO_ROOT / "src"
if str(SRC_ROOT) not in sys.path:
    sys.path.insert(0, str(SRC_ROOT))

from executors.align_connectors_executor import AlignConnectorsExecutor  # noqa: E402
from executors.guarded_insert_executor import GuardedInsertExecutor  # noqa: E402
from executors.observe_connectors_executor import ObserveConnectorsExecutor  # noqa: E402
from executors.scripted_air_assembly_executor import (  # noqa: E402
    ScriptedAirFixtureMoveExecutor,
    ScriptedAirPreInsertMoveExecutor,
)


ORDER = [
    "move_target_to_fixture",
    "move_source_to_pre_insert",
    "observe_connectors",
    "align_connectors",
    "guarded_insert",
]


def run_step(name: str, runtime: dict, source: str, target: str) -> dict:
    if name == "move_target_to_fixture":
        return ScriptedAirFixtureMoveExecutor(REPO_ROOT).execute(runtime, name, {"arm": "left", "target_block": target})
    if name == "move_source_to_pre_insert":
        return ScriptedAirPreInsertMoveExecutor(REPO_ROOT).execute(
            runtime, name, {"arm": "right", "source_block": source, "target_block": target}
        )
    if name == "observe_connectors":
        return ObserveConnectorsExecutor(REPO_ROOT).execute(
            runtime, name, {"arm": "right", "fixture_arm": "left", "source_block": source, "target_block": target}
        )
    if name == "align_connectors":
        return AlignConnectorsExecutor(REPO_ROOT).execute(
            runtime, name, {"arm": "right", "fixture_arm": "left", "source_block": source, "target_block": target}
        )
    if name == "guarded_insert":
        return GuardedInsertExecutor(REPO_ROOT).execute(
            runtime, name, {"arm": "right", "fixture_arm": "left", "source_block": source, "target_block": target}
        )
    raise ValueError(f"Unknown step: {name}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Run guarded local insert MVP stages.")
    parser.add_argument("--source", default="red_block")
    parser.add_argument("--target", default="blue_block")
    parser.add_argument("--source-preloaded", action="store_true")
    parser.add_argument("--target-preloaded", action="store_true")
    parser.add_argument("--mode", choices=["mock", "real"], default="mock")
    parser.add_argument("--execute-real", action="store_true")
    parser.add_argument("--stop-after", choices=ORDER, default=None)
    parser.add_argument("--max-insert-depth-mm", type=float, default=None)
    args = parser.parse_args()

    dry_run = not (args.mode == "real" and args.execute_real)
    runtime = {
        "mode": args.mode,
        "dry_run": dry_run,
        "dual_arm_config": {"arms": {"active_manipulation_arm": "right", "stabilization_arm": "left"}},
    }
    run_id = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    trace = []
    ok_all = True
    for step in ORDER:
        if step == "move_target_to_fixture" and args.target_preloaded:
            # Preloaded means blue is already in left gripper, but still move left arm to fixture.
            pass
        result = run_step(step, runtime, args.source, args.target)
        trace.append({"skill": step, "result": result})
        control = result.get("control_result") or {}
        vision = result.get("vision_result") or {}
        success = bool(control.get("success", True)) and bool(vision.get("success", True))
        ok_all = ok_all and success
        if not success:
            break
        if args.stop_after == step:
            break

    payload = {
        "stage": "stage4_air_bimanual_local_alignment",
        "run_id": run_id,
        "task": f"connect_{args.source}_to_{args.target}",
        "source_block": args.source,
        "target_block": args.target,
        "source_preloaded": bool(args.source_preloaded),
        "target_preloaded": bool(args.target_preloaded),
        "mode": args.mode,
        "dry_run": dry_run,
        "trace": trace,
        "result": "success" if ok_all else "failure",
    }
    out_dir = REPO_ROOT / "logs" / "runs"
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"{run_id}_local_bimanual_assembly.json"
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (REPO_ROOT / "logs" / "latest_run.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"saved_run: {path}")
    print(json.dumps(payload["trace"], ensure_ascii=False, indent=2))
    return 0 if payload["result"] == "success" else 1


if __name__ == "__main__":
    raise SystemExit(main())
