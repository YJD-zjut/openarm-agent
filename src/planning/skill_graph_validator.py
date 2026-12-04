from __future__ import annotations

from planning.assembly_goal_graph import ExecutableSkillStep, ValidatedGoalGraph


class SkillGraphValidator:
    def __init__(self, assembly_objects_cfg: dict, executor_cfg: dict, dual_arm_cfg: dict | None = None):
        self.objects_cfg = assembly_objects_cfg["objects"]
        self.supported_relations = set(assembly_objects_cfg.get("supported_relations", []))
        self.relation_aliases = assembly_objects_cfg.get("relation_aliases", {})
        self.executors_cfg = executor_cfg.get("executors", {})
        self.dual_arm_cfg = dual_arm_cfg or {}
        arms_cfg = self.dual_arm_cfg.get("arms", {})
        self.active_arm = arms_cfg.get("active_manipulation_arm", "right")
        self.stabilization_arm = arms_cfg.get("stabilization_arm", "left")
        self.stabilization_enabled = bool(self.dual_arm_cfg.get("stabilization", {}).get("enabled", True))
        self.assembly_strategy = self.dual_arm_cfg.get("assembly_strategy", {}).get("active", "table_stabilized")

    def validate_and_expand(self, goal_graph) -> tuple[ValidatedGoalGraph, list[ExecutableSkillStep]]:
        objects = list(goal_graph.objects)
        for object_name in objects:
            if object_name not in self.objects_cfg:
                raise ValueError(f"Unknown assembly object: {object_name}")

        validated_relations = []
        for relation in goal_graph.relations:
            normalized_relation = self.relation_aliases.get(relation.relation, relation.relation)
            if normalized_relation not in self.supported_relations:
                raise ValueError(f"Unsupported relation: {relation.relation}")
            validated_relations.append(
                {
                    "relation": normalized_relation,
                    "upper": relation.upper,
                    "lower": relation.lower,
                }
            )

        validated_steps = []
        executable: list[ExecutableSkillStep] = []
        required_objects = sorted(set(objects))
        executable.append(
            ExecutableSkillStep(
                skill="detect_blocks",
                args={"required_objects": required_objects},
                executor=self._executor_for("detect_blocks"),
            )
        )

        for step in goal_graph.suggested_steps:
            if step.action != "connect":
                raise ValueError(f"Unsupported suggested action: {step.action}")
            if step.source not in self.objects_cfg or step.target not in self.objects_cfg:
                raise ValueError(f"Unknown connect step: {step.source} -> {step.target}")
            validated_steps.append({"action": step.action, "source": step.source, "target": step.target})
            executable.extend(self._expand_connect(step.source, step.target))

        return (
            ValidatedGoalGraph(
                task_type=goal_graph.task_type,
                objects=objects,
                relations=validated_relations,
                suggested_steps=validated_steps,
            ),
            executable,
        )

    def _expand_connect(self, source: str, target: str) -> list[ExecutableSkillStep]:
        if self.assembly_strategy == "air_bimanual":
            return self._expand_air_bimanual_connect(source, target)
        return self._expand_table_stabilized_connect(source, target)

    def _expand_table_stabilized_connect(self, source: str, target: str) -> list[ExecutableSkillStep]:
        steps = []
        if self.stabilization_enabled:
            steps.extend(
                [
                    ExecutableSkillStep(
                        "move_to_target_block_for_stabilization",
                        {"arm": self.stabilization_arm, "target_block": target},
                        self._executor_for("move_to_target_block_for_stabilization"),
                    ),
                    ExecutableSkillStep(
                        "stabilize_target_block",
                        {"arm": self.stabilization_arm, "target_block": target},
                        self._executor_for("stabilize_target_block"),
                    ),
                ]
            )

        steps.extend(
            [
                ExecutableSkillStep(
                    "move_to_source_block",
                    {"arm": self.active_arm, "source_block": source},
                    self._executor_for("move_to_source_block"),
                ),
                ExecutableSkillStep(
                    "grasp_block",
                    {"arm": self.active_arm, "source_block": source},
                    self._executor_for("grasp_block"),
                ),
                ExecutableSkillStep(
                    "lift_block",
                    {"arm": self.active_arm, "source_block": source},
                    self._executor_for("lift_block"),
                ),
                ExecutableSkillStep(
                    "move_to_target_block",
                    {"arm": self.active_arm, "source_block": source, "target_block": target},
                    self._executor_for("move_to_target_block"),
                ),
                ExecutableSkillStep(
                    "align_and_press",
                    {"arm": self.active_arm, "source_block": source, "target_block": target},
                    self._executor_for("align_and_press"),
                ),
                ExecutableSkillStep(
                    "release_block",
                    {"arm": self.active_arm, "source_block": source},
                    self._executor_for("release_block"),
                ),
            ]
        )

        if self.stabilization_enabled:
            steps.append(
                ExecutableSkillStep(
                    "release_target_block",
                    {"arm": self.stabilization_arm, "target_block": target},
                    self._executor_for("release_target_block"),
                )
            )

        steps.append(
            ExecutableSkillStep(
                "verify_connection",
                {"source_block": source, "target_block": target},
                self._executor_for("verify_connection"),
            )
        )
        return steps

    def _expand_air_bimanual_connect(self, source: str, target: str) -> list[ExecutableSkillStep]:
        return [
            ExecutableSkillStep(
                "grasp_block",
                {"arm": self.active_arm, "source_block": source},
                self._executor_for("grasp_block"),
            ),
            ExecutableSkillStep(
                "grasp_target_block",
                {"arm": self.stabilization_arm, "target_block": target},
                self._executor_for("grasp_target_block"),
            ),
            ExecutableSkillStep(
                "move_target_to_fixture",
                {"arm": self.stabilization_arm, "target_block": target},
                self._executor_for("move_target_to_fixture"),
            ),
            ExecutableSkillStep(
                "move_source_to_pre_insert",
                {"arm": self.active_arm, "source_block": source, "target_block": target},
                self._executor_for("move_source_to_pre_insert"),
            ),
            ExecutableSkillStep(
                "observe_connectors",
                {"arm": self.active_arm, "source_block": source, "target_block": target, "fixture_arm": self.stabilization_arm},
                self._executor_for("observe_connectors"),
            ),
            ExecutableSkillStep(
                "align_connectors",
                {"arm": self.active_arm, "source_block": source, "target_block": target, "fixture_arm": self.stabilization_arm},
                self._executor_for("align_connectors"),
            ),
            ExecutableSkillStep(
                "guarded_insert",
                {"arm": self.active_arm, "source_block": source, "target_block": target, "fixture_arm": self.stabilization_arm},
                self._executor_for("guarded_insert"),
            ),
            ExecutableSkillStep(
                "release_block",
                {"arm": self.active_arm, "source_block": source},
                self._executor_for("release_block"),
            ),
            ExecutableSkillStep(
                "verify_connection",
                {"source_block": source, "target_block": target, "assembly_mode": "air_bimanual"},
                self._executor_for("verify_connection"),
            ),
        ]

    def _executor_for(self, skill_name: str) -> str:
        try:
            return self.executors_cfg[skill_name]["active"]
        except KeyError as exc:
            raise ValueError(f"No active executor configured for {skill_name}") from exc
