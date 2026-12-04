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

from assembly.assembly_graph import AssemblyGraph
from assembly.assembly_state import AssemblyState
from skills.incremental_assembly_planner import plan_next_increment
from skills.parse_task import parse_assembly_task
from skills.select_next_connector import select_next_connector
from skills.select_support_block import select_support_block
from skills.update_assembly_state import update_assembly_state


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Dry-run the L-subassembly sequence: B anchor peg into C.bottom_hole, then D.peg into B.right_hole."
    )
    parser.add_argument("--instruction", default="构建L子装配体")
    parser.add_argument("--simulate-all", action="store_true", default=True)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    goal = parse_assembly_task(args.instruction)
    graph = AssemblyGraph()
    block_ids = sorted({goal.root_block, *[c.source_block for c in goal.connections], *[c.target_block for c in goal.connections]})
    for block_id in block_ids:
        graph.add_block(block_id)
    state = AssemblyState(graph=graph, root_block=goal.root_block)

    increments = []
    while True:
        next_connection = select_next_connector(goal, state)
        if next_connection is None:
            break
        support = select_support_block(state, next_connection)
        skill_plan = [step.to_dict() for step in plan_next_increment(goal, state)]
        increments.append(
            {
                "next_connection": next_connection.to_dict(),
                "support_block_selection": support.to_dict(),
                "skill_plan": skill_plan,
                "assembly_state_before": state.to_dict(),
            }
        )
        if not args.simulate_all:
            break
        update_assembly_state(state, next_connection, confidence=1.0)

    payload = {
        "goal": goal.to_dict(),
        "increments": increments,
        "final_assembly_state": state.to_dict(),
    }
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
