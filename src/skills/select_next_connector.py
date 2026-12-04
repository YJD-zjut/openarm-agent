from __future__ import annotations

from assembly.assembly_state import AssemblyState
from skills.parse_task import AssemblyConnectionGoal, AssemblyTaskGoal


def select_next_connector(goal: AssemblyTaskGoal, state: AssemblyState) -> AssemblyConnectionGoal | None:
    for connection in goal.connections:
        if not state.graph.is_connected(
            connection.source_block,
            connection.source_connector,
            connection.target_block,
            connection.target_connector,
        ):
            return connection
    return None
