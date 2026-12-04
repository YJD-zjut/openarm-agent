from __future__ import annotations

from assembly.assembly_state import AssemblyState
from skills.parse_task import AssemblyConnectionGoal


def update_assembly_state(
    state: AssemblyState,
    connection: AssemblyConnectionGoal,
    *,
    confidence: float | None = None,
    relative_pose: list[list[float]] | None = None,
) -> AssemblyState:
    state.mark_connection_success(
        source_block=connection.source_block,
        source_connector=connection.source_connector,
        target_block=connection.target_block,
        target_connector=connection.target_connector,
        confidence=confidence,
        relative_pose=relative_pose,
    )
    return state
