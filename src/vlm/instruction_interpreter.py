from __future__ import annotations

from vlm.prompts import instruction_parse_prompt
from vlm.schemas import AssemblyGoalGraph


class InstructionInterpreter:
    def __init__(self, vlm_client, assembly_objects_cfg: dict):
        self.vlm_client = vlm_client
        self.assembly_objects_cfg = assembly_objects_cfg
        self.object_names = list(assembly_objects_cfg["objects"].keys())
        self.supported_relations = list(assembly_objects_cfg.get("supported_relations", []))

    def interpret(self, instruction: str) -> tuple[dict, AssemblyGoalGraph]:
        fallback = self._rule_fallback(instruction)
        prompt = instruction_parse_prompt(instruction, self.object_names, self.supported_relations)
        raw_output = self.vlm_client.complete_json(prompt, fallback)
        goal_graph = AssemblyGoalGraph.from_dict(raw_output["content"])
        return raw_output, goal_graph

    def _rule_fallback(self, instruction: str) -> dict:
        normalized = instruction.replace("请", "").replace("一个", "")
        if "红色" in normalized and "蓝色" in normalized and "连接" in normalized:
            return {
                "task_type": "block_assembly",
                "objects": ["red_block", "blue_block"],
                "relations": [{"relation": "on", "upper": "red_block", "lower": "blue_block"}],
                "suggested_steps": [{"action": "connect", "source": "red_block", "target": "blue_block"}],
            }
        if "蓝色" in normalized and "红色" in normalized and "绿色" in normalized and "三层" in normalized:
            return {
                "task_type": "block_assembly",
                "objects": ["blue_block", "red_block", "green_block"],
                "relations": [
                    {"relation": "on", "upper": "red_block", "lower": "blue_block"},
                    {"relation": "on", "upper": "green_block", "lower": "red_block"},
                ],
                "suggested_steps": [
                    {"action": "connect", "source": "red_block", "target": "blue_block"},
                    {"action": "connect", "source": "green_block", "target": "red_block"},
                ],
            }
        colors = []
        for color, object_name in {
            "红色": "red_block",
            "蓝色": "blue_block",
            "绿色": "green_block",
            "黄色": "yellow_block",
        }.items():
            if color in normalized:
                colors.append(object_name)
        relations = []
        steps = []
        for idx in range(1, len(colors)):
            relations.append({"relation": "on", "upper": colors[idx], "lower": colors[idx - 1]})
            steps.append({"action": "connect", "source": colors[idx], "target": colors[idx - 1]})
        return {
            "task_type": "block_assembly",
            "objects": colors,
            "relations": relations,
            "suggested_steps": steps,
        }

