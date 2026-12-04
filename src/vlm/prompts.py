from __future__ import annotations


def instruction_parse_prompt(instruction: str, supported_objects: list[str], supported_relations: list[str]) -> str:
    objects = ", ".join(supported_objects)
    relations = ", ".join(supported_relations)
    return (
        "You are a planner for toy block assembly.\n"
        f"Supported objects: {objects}\n"
        f"Supported relations: {relations}\n"
        "Return a JSON object with keys task_type, objects, relations, suggested_steps.\n"
        f"Instruction: {instruction}"
    )


def semantic_judge_prompt(skill_name: str, skill_args: dict) -> str:
    return (
        "You are a semantic evaluator for block assembly.\n"
        f"Skill: {skill_name}\n"
        f"Arguments: {skill_args}\n"
        "Return JSON with success, confidence, reason."
    )

