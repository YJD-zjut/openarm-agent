from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from assembly.assembly_state import AssemblyState
from skills.parse_task import AssemblyConnectionGoal


@dataclass(frozen=True)
class SupportBlockSelection:
    support_block: str
    score: float
    reasons: dict[str, float]

    def to_dict(self) -> dict[str, Any]:
        return {
            "support_block": self.support_block,
            "score": float(self.score),
            "reasons": {key: float(value) for key, value in self.reasons.items()},
        }


OPPOSITE_HOLE = {
    "peg": "bottom_hole",
    "left_hole": "right_hole",
    "right_hole": "left_hole",
    "front_hole": "back_hole",
    "back_hole": "front_hole",
    "bottom_hole": "peg",
}


def select_support_block(state: AssemblyState, next_connection: AssemblyConnectionGoal) -> SupportBlockSelection:
    assembly_blocks = state.graph.assembly_blocks()
    if not assembly_blocks:
        return SupportBlockSelection(
            support_block=next_connection.target_block,
            score=1.0,
            reasons={"target_is_anchor": 1.0},
        )
    if next_connection.target_block not in assembly_blocks:
        raise ValueError(
            f"Target block {next_connection.target_block} is not in current assembly; "
            "incremental assembly expects new blocks to connect to the existing assembly."
        )

    best: SupportBlockSelection | None = None
    for block_id in sorted(assembly_blocks):
        block = state.graph.get_block(block_id)
        degree = sum(
            1
            for edge in state.graph.edges
            if edge.source_block == block_id or edge.target_block == block_id
        )
        is_target = 1.0 if block_id == next_connection.target_block else 0.0
        target_connector_clear = 1.0
        if block_id == next_connection.target_block:
            target_connector_clear = 1.0 if not block.connectors[next_connection.target_connector].occupied else -1.0
        avoid_next_face = 1.0
        blocked_grasp_face = OPPOSITE_HOLE.get(next_connection.target_connector)
        if block_id == next_connection.target_block and blocked_grasp_face:
            avoid_next_face = 1.0 if blocked_grasp_face in state.graph.free_holes(block_id) else 0.2
        reasons = {
            "is_target_block": is_target,
            "connection_degree": float(degree),
            "target_connector_clear": target_connector_clear,
            "opposite_face_available_for_grasp": avoid_next_face,
        }
        score = 3.0 * is_target + 0.5 * degree + 2.0 * target_connector_clear + avoid_next_face
        candidate = SupportBlockSelection(block_id, score, reasons)
        if best is None or candidate.score > best.score:
            best = candidate
    assert best is not None
    return best
