from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from assembly.assembly_state import AssemblyState
from skills.parse_task import AssemblyConnectionGoal, AssemblyTaskGoal
from skills.select_next_connector import select_next_connector
from skills.select_support_block import select_support_block


@dataclass(frozen=True)
class SkillStep:
    skill: str
    args: dict[str, Any]
    executor: str = "not_bound"

    def to_dict(self) -> dict[str, Any]:
        return {"skill": self.skill, "args": dict(self.args), "executor": self.executor}


# Assembly-level names reuse existing Stage4 executors where the contract is
# compatible. Unbound skills remain explicit until their real inputs exist.
ASSEMBLY_EXECUTOR_BINDINGS = {
    "detect_block": "yolo_detector",
    "grasp_single_block": "pointcloud_guided_grasp",
    "grasp_block_in_assembly": "pointcloud_guided_grasp",
    "move_to_pre_contact": "scripted_air_pre_insert_move",
    "local_connector_insertion": "guarded_incremental_insert",
    "verify_connection": "vlm_connection_judge",
}


def bound_step(skill: str, args: dict[str, Any]) -> SkillStep:
    return SkillStep(skill, args, ASSEMBLY_EXECUTOR_BINDINGS.get(skill, "not_bound"))


def plan_next_increment(goal: AssemblyTaskGoal, state: AssemblyState) -> list[SkillStep]:
    next_connection = select_next_connector(goal, state)
    if next_connection is None:
        return []
    support = select_support_block(state, next_connection)
    return expand_connector_step(next_connection, state, support.support_block)


def expand_connector_step(
    connection: AssemblyConnectionGoal,
    state: AssemblyState,
    support_block: str,
) -> list[SkillStep]:
    source_in_assembly = connection.source_block in state.graph.assembly_blocks()
    target_in_assembly = connection.target_block in state.graph.assembly_blocks()
    steps = [
        bound_step("detect_block", {"block_id": connection.source_block}),
        bound_step(
            "estimate_connector_pose",
            {
                "source_block": connection.source_block,
                "source_connector": connection.source_connector,
                "target_block": connection.target_block,
                "target_connector": connection.target_connector,
            },
        ),
    ]
    if target_in_assembly:
        steps.append(
            bound_step(
                "grasp_block_in_assembly",
                {
                    "support_block": support_block,
                    "avoid_connector": connection.target_connector,
                    "arm": "left",
                },
            )
        )
    else:
        steps.append(bound_step("grasp_single_block", {"block_id": connection.target_block, "arm": "left"}))
    if source_in_assembly:
        steps.append(
            bound_step(
                "grasp_block_in_assembly",
                {"support_block": connection.source_block, "avoid_connector": connection.source_connector, "arm": "right"},
            )
        )
    else:
        steps.append(bound_step("grasp_single_block", {"block_id": connection.source_block, "arm": "right"}))
    steps.extend(
        [
            bound_step(
                "orient_source_block",
                {
                    "source_block": connection.source_block,
                    "source_connector": connection.source_connector,
                    "target_block": connection.target_block,
                    "target_connector": connection.target_connector,
                },
            ),
            bound_step(
                "move_to_pre_contact",
                {
                    "source_block": connection.source_block,
                    "target_block": connection.target_block,
                    "pre_contact_offset_m": 0.008,
                },
            ),
            bound_step(
                "local_connector_insertion",
                {
                    "source_block": connection.source_block,
                    "source_connector": connection.source_connector,
                    "target_block": connection.target_block,
                    "target_connector": connection.target_connector,
                    "policy": "local_vla_connector_policy",
                },
            ),
            bound_step("verify_connection", connection.to_dict()),
            bound_step("update_assembly_state", connection.to_dict()),
        ]
    )
    return steps
