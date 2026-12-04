from __future__ import annotations

import argparse
from pathlib import Path

import yaml

from context import ExecutionContext
from evaluators.grasp_evaluator import GraspEvaluator
from evaluators.place_evaluator import PlaceEvaluator
from evaluators.pose_evaluator import PoseEvaluator
from evaluators.success_evaluator import SuccessEvaluator
from evaluators.visibility_evaluator import VisibilityEvaluator
from executors.scripted_executor import ScriptedExecutor
from llm.rule_parser import RuleTaskParser
from logger import RunLogger, setup_logger
from planner import SkillGraphPlanner
from robot.mock_robot import MockRobot
from robot.openarm_client import OpenArmClient
from skill_graph import SkillNode
from validator import SkillValidator


REPO_ROOT = Path(__file__).resolve().parent.parent


def load_yaml(name: str) -> dict:
    with (REPO_ROOT / "config" / name).open("r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def str_to_bool(value: str | bool) -> bool:
    if isinstance(value, bool):
        return value
    lowered = value.lower()
    if lowered in {"1", "true", "yes", "y", "on"}:
        return True
    if lowered in {"0", "false", "no", "n", "off"}:
        return False
    raise argparse.ArgumentTypeError(f"Invalid boolean value: {value}")


def build_skill_nodes(graph_cfg: dict) -> dict[str, SkillNode]:
    nodes = {}
    for name, spec in graph_cfg["skills"].items():
        nodes[name] = SkillNode(
            name=name,
            executor=spec["executor"],
            evaluator=spec["evaluator"],
            preconditions=list(spec["preconditions"]),
            postconditions=list(spec["postconditions"]),
            next_skills=list(spec["next"]),
        )
    return nodes


def build_skill_plan(skill_names: list[str], nodes: dict[str, SkillNode]) -> list[dict]:
    plan = []
    for skill_name in skill_names:
        node = nodes[skill_name]
        plan.append(
            {
                "skill": node.name,
                "executor": node.executor,
                "evaluator": node.evaluator,
                "preconditions": list(node.preconditions),
                "postconditions": list(node.postconditions),
            }
        )
    return plan


def resolve_execution_window(
    skill_names: list[str],
    start_from: str | None,
    stop_after: str | None,
) -> tuple[list[str], list[str]]:
    if not skill_names:
        return [], []

    if start_from is None:
        start_index = 0
    else:
        try:
            start_index = skill_names.index(start_from)
        except ValueError as exc:
            raise ValueError(f"Unknown start-from skill: {start_from}") from exc

    if stop_after is not None and stop_after not in skill_names:
        raise ValueError(f"Unknown stop-after skill: {stop_after}")
    if stop_after is not None and skill_names.index(stop_after) < start_index:
        raise ValueError("--stop-after must not come before --start-from")

    skipped = skill_names[:start_index]
    execution_skills = skill_names[start_index:]
    return execution_skills, skipped


def seed_resume_context(ctx: ExecutionContext, skipped_skill_names: list[str], nodes: dict[str, SkillNode], robot) -> None:
    if not skipped_skill_names:
        return

    for skill_name in skipped_skill_names:
        if skill_name == "detect_object":
            robot.execute_skill(skill_name, ctx)
        ctx.mark(*nodes[skill_name].postconditions)


def resolve_task(args, demo_cfg: dict, parser_impl: RuleTaskParser) -> tuple[str, dict]:
    if args.instruction:
        instruction = args.instruction
        parsed = parser_impl.parse(instruction)
        return instruction, parsed

    if not args.demo_task:
        raise ValueError("Provide either --instruction or --demo_task.")

    try:
        demo = demo_cfg["demo_tasks"][args.demo_task]
    except KeyError as exc:
        raise ValueError(f"Unknown demo_task: {args.demo_task}") from exc

    instruction = demo["instruction"]
    parsed = {
        "task_type": demo["task_type"],
        "object_name": demo["object_name"],
        "target_name": demo["target_name"],
    }
    return instruction, parsed


def resolve_mode(args) -> tuple[str, bool]:
    if args.mode:
        mode = args.mode
    elif args.real:
        mode = "real"
    else:
        mode = "mock"

    if args.mock and args.real:
        raise ValueError("Choose either --mock or --real, not both.")
    if args.mock and mode != "mock":
        raise ValueError("--mock conflicts with --mode real")
    if args.real and mode != "real":
        raise ValueError("--real conflicts with --mode mock")

    dry_run = bool(args.dry_run)
    if mode == "real" and not args.execute_real:
        dry_run = True
    if mode == "mock":
        dry_run = False
    return mode, dry_run


def maybe_confirm(args, logger, node: SkillNode) -> bool:
    if not args.manual_confirm:
        return True
    answer = input(f"Execute skill {node.name}? [y/N]: ").strip().lower()
    if answer in {"y", "yes"}:
        return True
    logger.warning("Manual confirmation rejected for skill %s", node.name)
    return False


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--instruction", default=None)
    parser.add_argument("--demo_task", default=None)
    parser.add_argument(
        "--go_to_ready",
        action="store_true",
        help="Only move the robot to the configured startup clearance teaching point, then exit.",
    )
    parser.add_argument(
        "--go_to_observe",
        action="store_true",
        help="Only move the robot to the camera-observation teaching point, then exit.",
    )
    parser.add_argument("--mode", choices=["mock", "real"], default=None)
    parser.add_argument("--mock", action="store_true", help="Run the mock demo path.")
    parser.add_argument(
        "--real",
        action="store_true",
        help="Use the OpenArm adapter. Default is dry-run unless config enables execution.",
    )
    parser.add_argument(
        "--dry_run",
        action="store_true",
        help="Generate and log commands without executing real robot motion.",
    )
    parser.add_argument(
        "--manual_confirm",
        action=argparse.BooleanOptionalAction,
        default=None,
        help="Require terminal confirmation before each skill executes.",
    )
    parser.add_argument(
        "--execute-real",
        action="store_true",
        help="Actually execute OpenArm commands instead of only logging them.",
    )
    parser.add_argument(
        "--stop-after",
        default=None,
        help="Stop immediately after the specified skill executes, e.g. grasp_object.",
    )
    parser.add_argument(
        "--start-from",
        default=None,
        help="Start execution from the specified skill instead of always starting from the beginning.",
    )
    parser.add_argument(
        "--save_log",
        type=str_to_bool,
        default=True,
        help="Whether to persist run logs to logs/runs and logs/latest_run.json.",
    )
    parser.add_argument(
        "--fail_at",
        default=None,
        help="Inject a failure at the specified skill for testing.",
    )
    args = parser.parse_args()

    logger = setup_logger()
    run_logger = RunLogger(REPO_ROOT, enabled=args.save_log)
    parser_impl = RuleTaskParser()
    graph_cfg = load_yaml("skill_graph.yaml")
    task_cfg = load_yaml("task_templates.yaml")
    demo_cfg = load_yaml("demo_tasks.yaml")
    object_cfg = load_yaml("objects.yaml")
    robot_cfg = load_yaml("robot_config.yaml")["robot"]
    nodes = build_skill_nodes(graph_cfg)
    planner = SkillGraphPlanner(task_cfg, graph_cfg)
    validator = SkillValidator()
    evaluators = {
        "visibility_evaluator": VisibilityEvaluator(),
        "pose_evaluator": PoseEvaluator(),
        "grasp_evaluator": GraspEvaluator(),
        "place_evaluator": PlaceEvaluator(),
        "success_evaluator": SuccessEvaluator(),
    }

    mode, dry_run = resolve_mode(args)
    manual_confirm = args.manual_confirm
    if manual_confirm is None:
        manual_confirm = mode == "real" and not dry_run and bool(robot_cfg.get("manual_confirm", False))

    if args.go_to_ready and args.go_to_observe:
        raise ValueError("Choose either --go_to_ready or --go_to_observe, not both.")

    if args.go_to_ready or args.go_to_observe:
        command_name = "go_to_ready" if args.go_to_ready else "go_to_observe"
        postcondition = "at_ready_pose" if args.go_to_ready else "at_observe_pose"
        instruction = "go to ready"
        if args.go_to_observe:
            instruction = "go to observe"
        task = {"task_type": command_name, "object_name": None, "target_name": None}
        skill_names = [command_name]
        skill_plan = [
            {
                "skill": command_name,
                "executor": "scripted_executor",
                "evaluator": "pose_evaluator",
                "preconditions": [],
                "postconditions": [postcondition],
            }
        ]
    else:
        instruction, task = resolve_task(args, demo_cfg, parser_impl)
        skill_names = planner.plan(task["task_type"])
        skill_plan = build_skill_plan(skill_names, nodes)

    execution_skill_names, skipped_skill_names = resolve_execution_window(
        skill_names,
        args.start_from,
        args.stop_after,
    )

    run_logger.start_run(
        {
            "instruction": instruction,
            "mode": mode,
            "dry_run": dry_run,
            "manual_confirm": manual_confirm,
            "parser_type": parser_impl.__class__.__name__,
            "start_from": args.start_from,
            "skipped_skills": skipped_skill_names,
        }
    )
    run_logger.log_parsed_task(task)
    run_logger.log_skill_plan(skill_plan)

    if mode == "real":
        robot_cfg["mode"] = "real"
        robot_cfg["execute_commands"] = bool(args.execute_real and not args.dry_run)
        robot_cfg["object_catalog"] = object_cfg.get("objects", {})
        robot_cfg["target_catalog"] = object_cfg.get("targets", {})
        robot = OpenArmClient(robot_cfg, logger)
    else:
        robot = MockRobot()

    executor = ScriptedExecutor(robot=robot)
    robot.connect()
    ctx = ExecutionContext(
        task_type=task["task_type"],
        object_name=task["object_name"],
        target_name=task["target_name"],
        instruction=instruction,
    )
    logger.info("Parsed task: %s", task)

    exit_code = 0

    try:
        if args.go_to_ready or args.go_to_observe:
            command_name = "go_to_ready" if args.go_to_ready else "go_to_observe"
            point_name = (
                robot_cfg.get("safety", {}).get("ready_pose_name", "clearance_high")
                if args.go_to_ready
                else robot_cfg.get("observe_pose_name", "observe")
            )
            postcondition = "at_ready_pose" if args.go_to_ready else "at_observe_pose"
            target_pose = {f"{point_name}_joint_target_rad": robot.teaching_points.get(point_name, {}).get("joints")}
            run_logger.log_skill_start(command_name, "scripted_executor", target_pose=target_pose)
            if manual_confirm:
                answer = input(f"Execute {command_name}? [y/N]: ").strip().lower()
                if answer not in {"y", "yes"}:
                    ctx.failed_skill = command_name
                    ctx.failure_type = "manual_abort"
                    ctx.error_message = f"Manual confirmation rejected for {command_name}"
                    run_logger.log_skill_end(
                        command_name,
                        status="skipped",
                        postconditions=[postcondition],
                        error=ctx.error_message,
                    )
                    exit_code = 1
                    return exit_code
            if args.go_to_ready:
                robot.go_to_ready()
            else:
                robot.go_to_observe()
            run_logger.log_skill_end(
                command_name,
                status="success",
                postconditions=[postcondition],
                error=None,
            )
            ctx.task_success = True
            logger.info("%s complete", command_name)
            return 0

        if skipped_skill_names:
            logger.info(
                "Resume execution from %s | skipped startup skills=%s",
                execution_skill_names[0],
                skipped_skill_names,
            )
            seed_resume_context(ctx, skipped_skill_names, nodes, robot)
        else:
            preflight_ok, preflight_target, preflight_error = robot.preflight_check(dry_run=dry_run)
            if not preflight_ok:
                ctx.failed_skill = "preflight_check"
                ctx.failure_type = "not_at_ready_pose"
                ctx.error_message = preflight_error
                run_logger.log_skill_start("preflight_check", "safety_preflight", target_pose=preflight_target)
                run_logger.log_skill_end(
                    "preflight_check",
                    status="failed",
                    postconditions=[],
                    error=preflight_error,
                )
                exit_code = 1
                return exit_code
        for skill_name in execution_skill_names:
            node = nodes[skill_name]
            target_pose = robot.describe_skill_target(node.name, ctx)
            ok, missing = validator.check_preconditions(ctx, node)
            if not ok:
                ctx.failed_skill = node.name
                ctx.failed_condition = missing
                ctx.failure_type = "precondition_failure"
                ctx.error_message = f"Missing precondition: {missing}"
                run_logger.log_skill_start(node.name, node.executor, target_pose=target_pose)
                run_logger.log_skill_end(
                    node.name,
                    status="failed",
                    postconditions=list(node.postconditions),
                    error=ctx.error_message,
                )
                logger.error("Failed before %s: missing %s", node.name, missing)
                exit_code = 1
                break

            if args.fail_at == node.name:
                ctx.failed_skill = node.name
                ctx.failure_type = "injected_failure"
                ctx.error_message = f"Injected failure at {node.name}"
                ctx.suggested_repair = "Disable --fail_at or choose another skill."
                run_logger.log_skill_start(node.name, node.executor, target_pose=target_pose)
                run_logger.log_skill_end(
                    node.name,
                    status="failed",
                    postconditions=list(node.postconditions),
                    error=ctx.error_message,
                )
                logger.error(ctx.error_message)
                exit_code = 1
                break

            args.manual_confirm = manual_confirm
            if not maybe_confirm(args, logger, node):
                ctx.failed_skill = node.name
                ctx.failure_type = "manual_abort"
                ctx.error_message = f"Manual confirmation rejected for {node.name}"
                run_logger.log_skill_start(node.name, node.executor, target_pose=target_pose)
                run_logger.log_skill_end(
                    node.name,
                    status="skipped",
                    postconditions=list(node.postconditions),
                    error=ctx.error_message,
                )
                exit_code = 1
                break

            run_logger.log_skill_start(node.name, node.executor, target_pose=target_pose)
            try:
                executor.execute(ctx, node)
                passed = evaluators[node.evaluator].evaluate(ctx, node)
            except Exception as exc:
                ctx.failed_skill = node.name
                ctx.failure_type = "executor_exception"
                ctx.error_message = str(exc)
                run_logger.log_skill_end(
                    node.name,
                    status="failed",
                    postconditions=list(node.postconditions),
                    error=ctx.error_message,
                )
                logger.exception("Skill %s raised an exception", node.name)
                exit_code = 1
                break

            logger.info("Skill %s -> %s", node.name, "ok" if passed else "failed")
            if not passed:
                ctx.failed_skill = node.name
                ctx.failure_type = "evaluator_failure"
                ctx.error_message = f"Evaluator {node.evaluator} rejected {node.name}"
                run_logger.log_skill_end(
                    node.name,
                    status="failed",
                    postconditions=list(node.postconditions),
                    error=ctx.error_message,
                )
                exit_code = 1
                break

            run_logger.log_skill_end(
                node.name,
                status="success",
                postconditions=list(node.postconditions),
                error=None,
            )

            if args.stop_after == node.name:
                logger.info("Stopping after requested skill: %s", node.name)
                break
        else:
            logger.info("Task success: %s", ctx.task_success)
    finally:
        robot.disconnect()
        logger.info("Trace: %s", ctx.trace)
        if ctx.failed_skill:
            logger.info(
                "Failure localization: skill=%s condition=%s type=%s",
                ctx.failed_skill,
                ctx.failed_condition,
                ctx.failure_type,
            )
        run_logger.finish_run(
            task_success=ctx.task_success and ctx.failed_skill is None,
            failed_skill=ctx.failed_skill,
            failed_condition=ctx.failed_condition,
            failure_type=ctx.failure_type,
            error=ctx.error_message,
            suggested_repair=ctx.suggested_repair,
        )
        run_logger.save()

    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
