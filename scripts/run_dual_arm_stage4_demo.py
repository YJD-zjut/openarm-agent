#!/usr/bin/env python3
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import yaml

REPO_ROOT = Path(__file__).resolve().parents[1]
SRC_ROOT = REPO_ROOT / "src"
if str(SRC_ROOT) not in sys.path:
    sys.path.insert(0, str(SRC_ROOT))

from evaluators.control_evaluator import ControlEvaluator
from evaluators.decision_rules import decide
from evaluators.vlm_evaluator import VLMEvaluator
from evaluators.vision_evaluator import VisionEvaluator
from executors.dual_arm_executor_manager import DualArmExecutorManager
from executors.align_connectors_executor import AlignConnectorsExecutor
from executors.guarded_insert_executor import GuardedInsertExecutor
from executors.observe_connectors_executor import ObserveConnectorsExecutor
from executors.pointcloud_guided_grasp_executor import PointcloudGuidedGraspExecutor
from executors.scripted_air_assembly_executor import (
    ScriptedAirAlignInsertExecutor,
    ScriptedAirFixtureMoveExecutor,
    ScriptedAirPreInsertMoveExecutor,
    ScriptedAirTargetGraspExecutor,
)
from executors.scripted_align_press_executor import ScriptedAlignPressExecutor
from executors.scripted_grasp_executor import ScriptedGraspExecutor
from executors.scripted_left_release_executor import ScriptedLeftReleaseExecutor
from executors.scripted_left_stabilization_executor import (
    ScriptedLeftStabilizationExecutor,
    ScriptedLeftStabilizationMoveExecutor,
)
from executors.scripted_lift_executor import ScriptedLiftExecutor
from executors.scripted_move_executor import ScriptedMoveExecutor
from executors.scripted_release_executor import ScriptedReleaseExecutor
from logger import RunLogger, setup_logger
from perception.color_detector import ColorDetector
from perception.planar_calibration import PlanarCalibration
from perception.vlm_scene_parser import VLMSceneParser
from perception.yolo_detector import YOLODetector
from planning.instruction_planner import InstructionPlanner
from planning.skill_graph_validator import SkillGraphValidator
from robot.dual_arm_manager import DualArmManager
from vlm.instruction_interpreter import InstructionInterpreter
from vlm.semantic_judge import SemanticJudge
from vlm.vlm_client import VLMClient


def load_yaml(name: str) -> dict:
    return yaml.safe_load((REPO_ROOT / name).read_text(encoding="utf-8")) if "/" in name else yaml.safe_load((REPO_ROOT / "config" / name).read_text(encoding="utf-8"))


def str_to_bool(value: str | bool) -> bool:
    if isinstance(value, bool):
        return value
    lowered = value.lower()
    if lowered in {"1", "true", "yes", "y", "on"}:
        return True
    if lowered in {"0", "false", "no", "n", "off"}:
        return False
    raise argparse.ArgumentTypeError(f"Invalid boolean value: {value}")


def maybe_confirm(enabled: bool, prompt: str) -> bool:
    if not enabled:
        return True
    return input(f"{prompt} [y/N]: ").strip().lower() in {"y", "yes"}


class MockDualArmManager:
    def __init__(self, logger):
        self.logger = logger

    def connect(self) -> None:
        return

    def disconnect(self) -> None:
        return

    def preflight_check(self, dry_run: bool = False):
        return True, {"mode": "mock", "dry_run": dry_run}, None

    def move_to_pose_xyz(self, arm: str, x: float, y: float, z: float, note: str) -> None:
        self.logger.info("Mock %s | arm=%s pose=(%.3f, %.3f, %.3f)", note, arm, x, y, z)

    def open_gripper(self, arm: str, note: str = "open gripper") -> None:
        self.logger.info("Mock %s | arm=%s", note, arm)

    def close_gripper(self, arm: str, note: str = "close gripper") -> None:
        self.logger.info("Mock %s | arm=%s", note, arm)

    def go_to_ready(self, arm: str) -> None:
        self.logger.info("Mock go_to_ready | arm=%s", arm)


def build_detector_registry(assembly_cfg: dict, perception_cfg: dict):
    calibration = PlanarCalibration(REPO_ROOT / perception_cfg["perception"]["calibration"]["calibration_file"])
    yolo_cfg = dict(perception_cfg["perception"])
    yolo_cfg["repo_root"] = str(REPO_ROOT)
    return {
        "yolo_detector": YOLODetector(assembly_cfg, yolo_cfg, calibration),
        "color_detector": ColorDetector(assembly_cfg, calibration),
        "vlm_scene_parser": VLMSceneParser(assembly_cfg),
    }


def build_executor_registry(executor_cfg: dict | None = None):
    executors_cfg = (executor_cfg or {}).get("executors", {})
    return {
        "scripted_move": ScriptedMoveExecutor(),
        "vision_guided_scripted_grasp": ScriptedGraspExecutor(),
        "pointcloud_guided_grasp": PointcloudGuidedGraspExecutor(
            REPO_ROOT,
            executors_cfg.get("pointcloud_guided_grasp", {}),
        ),
        "scripted_lift": ScriptedLiftExecutor(),
        "scripted_release": ScriptedReleaseExecutor(),
        "scripted_align_press": ScriptedAlignPressExecutor(),
        "scripted_air_target_grasp": ScriptedAirTargetGraspExecutor(REPO_ROOT),
        "scripted_air_fixture_move": ScriptedAirFixtureMoveExecutor(REPO_ROOT),
        "scripted_air_pre_insert_move": ScriptedAirPreInsertMoveExecutor(REPO_ROOT),
        "scripted_air_align_insert": ScriptedAirAlignInsertExecutor(REPO_ROOT),
        "manual_connector_observer": ObserveConnectorsExecutor(REPO_ROOT),
        "local_visual_servo_align": AlignConnectorsExecutor(REPO_ROOT),
        "guarded_incremental_insert": GuardedInsertExecutor(REPO_ROOT),
        "act_align_and_press": ScriptedAlignPressExecutor(),
        "scripted_left_stabilization_move": ScriptedLeftStabilizationMoveExecutor(),
        "scripted_left_stabilize": ScriptedLeftStabilizationExecutor(),
        "scripted_left_release": ScriptedLeftReleaseExecutor(),
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--instruction", default=None)
    parser.add_argument("--demo_task", default=None)
    parser.add_argument("--mode", choices=["mock", "real"], default="mock")
    parser.add_argument("--dry_run", action="store_true")
    parser.add_argument("--execute-real", action="store_true")
    parser.add_argument("--stop-after", default=None)
    parser.add_argument("--manual_confirm", action=argparse.BooleanOptionalAction, default=None)
    parser.add_argument("--save_log", type=str_to_bool, default=True)
    args = parser.parse_args()

    logger = setup_logger()
    run_logger = RunLogger(REPO_ROOT, enabled=args.save_log)

    assembly_cfg = load_yaml("assembly_objects.yaml")
    stage4_demo_cfg = load_yaml("stage4_demo_tasks.yaml")
    executor_cfg = load_yaml("executor_config.yaml")
    vlm_cfg = load_yaml("vlm_config.yaml")
    perception_cfg = load_yaml("perception_config.yaml")
    dual_arm_cfg = load_yaml("dual_arm_config.yaml")
    evaluator_rules = load_yaml("evaluator_rules.yaml")["skill_evaluators"]
    robot_cfg = load_yaml("robot_config.yaml")["robot"]

    if args.instruction:
        instruction = args.instruction
    else:
        instruction = stage4_demo_cfg["demo_tasks"][args.demo_task]["instruction"]

    dry_run = bool(args.dry_run)
    if args.mode == "real" and not args.execute_real:
        dry_run = True

    manual_confirm = args.manual_confirm
    if manual_confirm is None:
        manual_confirm = args.mode == "real" and not dry_run and bool(robot_cfg.get("manual_confirm", False))

    run_logger.start_run(
        {
            "instruction": instruction,
            "mode": args.mode,
            "dry_run": dry_run,
            "manual_confirm": manual_confirm,
            "parser_type": "InstructionInterpreter",
            "run_file_label": "stage4",
        }
    )
    run_logger.set_field("task_instruction", instruction)
    run_logger.set_field("detector_used", perception_cfg["perception"]["detector"]["active"])
    run_logger.set_field("yolo_weights", perception_cfg["perception"]["yolo"]["weights"])
    run_logger.set_field("dual_arm_enabled", True)
    run_logger.set_field("active_manipulation_arm", dual_arm_cfg["arms"]["active_manipulation_arm"])
    run_logger.set_field("stabilization_arm", dual_arm_cfg["arms"]["stabilization_arm"])

    planner = InstructionPlanner(
        InstructionInterpreter(VLMClient(vlm_cfg), assembly_cfg),
        SkillGraphValidator(assembly_cfg, executor_cfg, dual_arm_cfg),
    )
    planning_bundle = planner.plan(instruction)
    run_logger.log_parsed_task({"task_type": "instruction_assembly", "object_name": None, "target_name": None})
    run_logger.set_field("vlm_raw_output", planning_bundle["vlm_raw_output"])
    run_logger.set_field("vlm_goal_graph", planning_bundle["vlm_goal_graph"])
    run_logger.set_field("validated_goal_graph", planning_bundle["validated_goal_graph"])
    run_logger.set_field("executable_skill_plan", planning_bundle["executable_skill_plan"])
    run_logger.log_skill_plan(
        [{"skill": item["skill"], "executor": item["executor"], "preconditions": [], "postconditions": []} for item in planning_bundle["executable_skill_plan"]]
    )

    if args.mode == "real":
        robot_cfg["mode"] = "real"
        robot_cfg["execute_commands"] = bool(args.execute_real and not dry_run)
        robot_cfg["arm_motion_mode"] = "moveit_script"
        arm_manager = DualArmManager(robot_cfg, dual_arm_cfg, logger)
    else:
        arm_manager = MockDualArmManager(logger)

    detector_registry = build_detector_registry(assembly_cfg, perception_cfg)
    executor_registry = build_executor_registry(executor_cfg)
    executor_manager = DualArmExecutorManager(executor_cfg["executors"], executor_registry, detector_registry)
    detector = executor_manager.get_detector(perception_cfg["perception"]["detector"]["active"])

    runtime = {
        "mode": args.mode,
        "dry_run": dry_run,
        "arm_manager": arm_manager,
        "robot_config": robot_cfg,
        "dual_arm_config": dual_arm_cfg,
        "scene_state": {},
        "perception_config": perception_cfg["perception"],
    }

    control_evaluator = ControlEvaluator()
    vision_evaluator = VisionEvaluator()
    vlm_evaluator = VLMEvaluator(SemanticJudge(VLMClient(vlm_cfg)))

    exit_code = 0
    try:
        arm_manager.connect()
        if args.mode == "real":
            preflight_ok, preflight_target, preflight_error = arm_manager.preflight_check(dry_run=dry_run)
            if not preflight_ok:
                run_logger.log_skill_start("preflight_check", "dual_arm_safety_preflight", target_pose=preflight_target)
                run_logger.update_skill_trace(
                    "preflight_check",
                    arm=preflight_target.get("arm"),
                    args={},
                    executor="dual_arm_safety_preflight",
                    control_result={"success": False, "arm": preflight_target.get("arm")},
                    vision_result={},
                    vlm_result={},
                    final_success=False,
                    failure_type="not_at_ready_pose",
                )
                run_logger.log_skill_end("preflight_check", "failed", [], preflight_error)
                run_logger.finish_run(
                    task_success=False,
                    failed_skill="preflight_check",
                    failure_type="not_at_ready_pose",
                    error=preflight_error,
                )
                run_logger.save()
                return 1

        for step in planning_bundle["executable_skill_plan"]:
            skill_name = step["skill"]
            skill_args = step["args"]
            executor_name = step["executor"]
            arm = skill_args.get("arm")

            if not maybe_confirm(manual_confirm, f"Execute skill {skill_name}?"):
                run_logger.log_skill_start(skill_name, executor_name, target_pose=skill_args)
                run_logger.update_skill_trace(
                    skill_name,
                    arm=arm,
                    args=skill_args,
                    executor=executor_name,
                    control_result={},
                    vision_result={},
                    vlm_result={},
                    final_success=False,
                    failure_type="manual_abort",
                )
                run_logger.log_skill_end(skill_name, "skipped", [], f"Manual confirmation rejected for {skill_name}")
                exit_code = 1
                break

            run_logger.log_skill_start(skill_name, executor_name, target_pose=skill_args)

            if skill_name == "detect_blocks":
                detections = detector.detect_blocks(skill_args["required_objects"])
                runtime["scene_state"] = detections
                executor_result = {
                    "control_result": {"success": True, "mode": "perception_only", "detector": detector.detector_name},
                    "vision_result": {
                        "success": True,
                        "detections": detections,
                        "require_world_xy": bool(perception_cfg["perception"]["output"].get("require_world_xy", True)),
                    },
                }
            elif skill_name == "verify_connection":
                executor_result = {"control_result": {"success": True, "mode": "judge_only"}, "vision_result": None}
            else:
                executor = executor_manager.get_executor(skill_name)
                executor_result = executor.execute(runtime, skill_name, skill_args)

            rule_cfg = evaluator_rules[skill_name]
            control_result = {"success": True, "skipped": True}
            vision_result = {"success": True, "skipped": True}
            vlm_result = {"success": True, "skipped": True}
            if rule_cfg.get("control_evaluator", False):
                control_result = control_evaluator.evaluate(skill_name, executor_result)
            if rule_cfg.get("vision_evaluator", False):
                vision_result = vision_evaluator.evaluate(skill_name, executor_result)
            if rule_cfg.get("vlm_evaluator", False):
                vlm_result = vlm_evaluator.evaluate(skill_name, skill_args, executor_result)

            final_success = decide(rule_cfg["decision_rule"], control_result, vision_result, vlm_result)
            failure_type = None if final_success else "skill_evaluator_failure"
            run_logger.update_skill_trace(
                skill_name,
                arm=arm,
                args=skill_args,
                executor=executor_name,
                control_result=control_result,
                vision_result=vision_result,
                vlm_result=vlm_result,
                final_success=final_success,
                failure_type=failure_type,
            )
            run_logger.log_skill_end(
                skill_name,
                "success" if final_success else "failed",
                [],
                None if final_success else f"Stage4 evaluator rejected {skill_name}",
            )

            if not final_success:
                run_logger.finish_run(
                    task_success=False,
                    failed_skill=skill_name,
                    failure_type=failure_type,
                    error=f"Stage4 evaluator rejected {skill_name}",
                )
                run_logger.save()
                return 1

            if args.stop_after == skill_name:
                logger.info("Stopping after requested skill: %s", skill_name)
                break

        run_logger.finish_run(task_success=True)
        run_logger.save()
        logger.info(
            "Trace: %s",
            [f"execute:{step['skill']}" for step in planning_bundle["executable_skill_plan"][: len(run_logger.run_data.get('skill_trace', []))]],
        )
        return exit_code
    finally:
        arm_manager.disconnect()


if __name__ == "__main__":
    raise SystemExit(main())
