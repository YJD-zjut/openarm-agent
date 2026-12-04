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
from skills.update_assembly_state import update_assembly_state


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Dry-run incremental Assembly Graph planning.")
    parser.add_argument("--instruction", default="搭建一个十字架")
    parser.add_argument("--simulate-all", action="store_true", help="Simulate successful insertions until the goal is complete.")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    goal = parse_assembly_task(args.instruction)
    graph = AssemblyGraph()
    for block_id in sorted({goal.root_block, *[c.source_block for c in goal.connections], *[c.target_block for c in goal.connections]}):
        graph.add_block(block_id)
    state = AssemblyState(graph=graph, root_block=goal.root_block)
    increments = []
    while True:
        next_connection = select_next_connector(goal, state)
        if next_connection is None:
            break
        steps = [step.to_dict() for step in plan_next_increment(goal, state)]
        increments.append({"next_connection": next_connection.to_dict(), "skill_plan": steps})
        if not args.simulate_all:
            break
        update_assembly_state(state, next_connection, confidence=1.0)
    payload = {
        "goal": goal.to_dict(),
        "increments": increments,
        "assembly_state": state.to_dict(),
    }
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
