from __future__ import annotations


class InstructionPlanner:
    def __init__(self, interpreter, validator):
        self.interpreter = interpreter
        self.validator = validator

    def plan(self, instruction: str) -> dict:
        vlm_raw_output, goal_graph = self.interpreter.interpret(instruction)
        validated_goal_graph, executable_skill_plan = self.validator.validate_and_expand(goal_graph)
        return {
            "vlm_raw_output": vlm_raw_output,
            "vlm_goal_graph": goal_graph.to_dict(),
            "validated_goal_graph": validated_goal_graph.to_dict(),
            "executable_skill_plan": [
                {"skill": step.skill, "args": step.args, "executor": step.executor}
                for step in executable_skill_plan
            ],
        }

