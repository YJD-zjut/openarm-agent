#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import yaml

REPO_ROOT = Path(__file__).resolve().parents[1]
SRC_ROOT = REPO_ROOT / "src"
if str(SRC_ROOT) not in sys.path:
    sys.path.insert(0, str(SRC_ROOT))

from planning.instruction_planner import InstructionPlanner
from planning.skill_graph_validator import SkillGraphValidator
from vlm.instruction_interpreter import InstructionInterpreter
from vlm.vlm_client import VLMClient


def load_yaml(name: str) -> dict:
    return yaml.safe_load((REPO_ROOT / "config" / name).read_text(encoding="utf-8"))


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--instruction", required=True)
    args = parser.parse_args()

    assembly_cfg = load_yaml("assembly_objects.yaml")
    executor_cfg = load_yaml("executor_config.yaml")
    dual_arm_cfg = load_yaml("dual_arm_config.yaml")
    vlm_cfg = load_yaml("vlm_config.yaml")

    planner = InstructionPlanner(
        InstructionInterpreter(VLMClient(vlm_cfg), assembly_cfg),
        SkillGraphValidator(assembly_cfg, executor_cfg, dual_arm_cfg),
    )
    result = planner.plan(args.instruction)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
