from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from assembly.assembly_state import AssemblyState


OPPOSITE_CONNECTOR = {
    "peg": "bottom_hole",
    "left_hole": "right_hole",
    "right_hole": "left_hole",
    "front_hole": "back_hole",
    "back_hole": "front_hole",
    "bottom_hole": "peg",
}

GRASP_APPROACH_CONNECTORS = ("left_hole", "right_hole", "front_hole", "back_hole", "bottom_hole")


@dataclass(frozen=True)
class AssemblyGraspPlan:
    support_block: str
    arm: str
    avoid_connector: str
    approach_connector: str
    blocked_connectors: list[str]
    score: float
    reasons: dict[str, float]

    def to_dict(self) -> dict[str, Any]:
        return {
            "support_block": self.support_block,
            "arm": self.arm,
            "avoid_connector": self.avoid_connector,
            "approach_connector": self.approach_connector,
            "blocked_connectors": list(self.blocked_connectors),
            "score": float(self.score),
            "reasons": {key: float(value) for key, value in self.reasons.items()},
        }


def plan_grasp_block_in_assembly(
    state: AssemblyState,
    *,
    support_block: str,
    avoid_connector: str,
    arm: str = "left",
) -> AssemblyGraspPlan:
    block = state.graph.get_block(support_block)
    if not block.in_assembly:
        raise ValueError(f"Support block {support_block} is not part of an assembly")
    if avoid_connector not in block.connectors:
        raise ValueError(f"Unknown avoid connector {support_block}.{avoid_connector}")

    candidates = []
    preferred = OPPOSITE_CONNECTOR.get(avoid_connector)
    for connector_name in GRASP_APPROACH_CONNECTORS:
        connector = block.connectors.get(connector_name)
        if connector is None:
            continue
        if connector_name == avoid_connector:
            continue
        is_free = 1.0 if not connector.occupied else 0.0
        is_preferred = 1.0 if connector_name == preferred else 0.0
        is_side = 1.0
        reasons = {
            "connector_free": is_free,
            "opposite_of_avoid_connector": is_preferred,
            "side_face": is_side,
        }
        score = 3.0 * is_free + 2.0 * is_preferred + is_side
        candidates.append((score, connector_name, reasons))

    if not candidates:
        raise ValueError(f"No grasp approach connector available for {support_block}")
    score, approach_connector, reasons = max(candidates, key=lambda item: (item[0], item[1]))
    return AssemblyGraspPlan(
        support_block=support_block,
        arm=arm,
        avoid_connector=avoid_connector,
        approach_connector=approach_connector,
        blocked_connectors=[approach_connector],
        score=score,
        reasons=reasons,
    )
