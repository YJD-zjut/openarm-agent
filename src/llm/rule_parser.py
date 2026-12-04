from __future__ import annotations

from llm.base_parser import BaseTaskParser


class RuleTaskParser(BaseTaskParser):
    def parse(self, instruction: str) -> dict:
        text = instruction.strip().lower()
        if ("红" in instruction and "蓝" in instruction) or ("red" in text and "blue" in text):
            return {
                "task_type": "put_object_into_container",
                "object_name": "red_block",
                "target_name": "blue_box",
            }
        raise ValueError(f"Rule parser cannot parse instruction: {instruction}")
