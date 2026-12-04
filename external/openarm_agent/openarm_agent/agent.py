import argparse
import json
import time
from dataclasses import asdict
from pathlib import Path
from uuid import uuid4

from .bridge import SkillRequest
from .config import MAX_STEPS, MODEL
from .evaluator import complete
from .observation_client import ObservationClient
from .perception import Scene
from .recovery import recovery_feedback
from .schemas import Skill, enum_object, validate
from .skill_graph import available
from .mock_gateway import MockGateway
from .skills import MockExecutor
from .vlm import decide, DeepSeekBackend, GPTBackend, QwenBackend


def run(instruction, *, fail_grasp_once=False, lose_reply_once=False,
        decision=decide, log_dir=Path("logs"), bridge=None, real_observation=False, camera="d435", observation_fixture=False):
    if bridge is None:
        bridge = (ObservationClient(camera=camera) if real_observation else
                  MockGateway(fail_grasp_once=fail_grasp_once, lose_reply_once=lose_reply_once))
    scene = None
    timeout = 5.0
    start = time.monotonic()
    trace = {
        "run_id": uuid4().hex, "instruction": instruction, "model_name": getattr(decision, "model", MODEL),
        "model_backend": getattr(decision, "name", "qwen"), "model_calls": [],
        "observations": [], "skill_graph_state": [], "agent_decisions": [],
        "skill_calls": [], "skill_results": [], "inference_latency": [],
        "recovery_actions": [], "failed_skill": None, "failure_type": None,
        "parsed_task": None, "communication": [], "final_result": "step_budget_exhausted",
    }

    def ask(prompt, schema, **inputs):
        try:
            output, latency = decision(prompt, schema, **inputs)
        finally:
            if getattr(decision, "last_call", None) is not None:
                trace["model_calls"].append(decision.last_call)
        trace["inference_latency"].append(latency)
        return validate(output, schema)

    try:
        observed_at = time.monotonic()
        snapshot = bridge.observe(timeout=timeout)
        if real_observation:
            trace["observe_ms"] = round((time.monotonic() - observed_at) * 1000, 2)
            trace["execution_mode"] = "local_mock_only"
            jpeg = snapshot.images[camera]
            trace["observations"].append({
                "source": "simulated_empty_detections_response" if observation_fixture else "robot_bridge",
                "revision": snapshot.revision,
                "detections": snapshot.detections,
                "captured_at": snapshot.captured_at.isoformat(), **snapshot.robot_state,
                "image_file": f"{trace['run_id']}-{camera}.jpg",
            })
            log_dir.mkdir(parents=True, exist_ok=True)
            (log_dir / trace["observations"][0]["image_file"]).write_bytes(jpeg)
            scene = Scene()
            params = {"object_id": "red_block"}
            choices = available(scene, params)
            trace["skill_graph_state"].append([skill.value for skill in choices])
            schema = enum_object(skill=[skill.value for skill in choices],
                                 object_id=scene.objects.keys() & params.values(),
                                 visibility=["visible", "not_visible", "uncertain"])
            target_candidates = [candidate for candidate in snapshot.detections
                                 if candidate["object_id"] == params["object_id"]]
            next_step = "verify_localization" if target_candidates else "collect_observation"
            localization_status = (
                "no_candidate" if not target_candidates else
                "unverified_not_for_motion" if any(
                    not candidate["base_frame_verified"] or not candidate["usable_for_motion"]
                    for candidate in target_candidates) else "candidate_present_read_only"
            )
            schema["required"].extend(["next_step", "localization_status", "evidence"])
            schema["properties"]["localization_status"] = {
                "type": "string", "enum": [localization_status],
            }
            schema["properties"]["next_step"] = {"type": "string", "enum": [next_step]}
            schema["properties"]["evidence"] = {
                "type": "string", "minLength": 1, "maxLength": 160,
            }
            choice = ask(
                f"用户任务：{instruction}。请根据随附 {camera.upper()} 图像判断是否看见红色方块。"
                f"同次观测的七轴关节信息：{snapshot.robot_state['joint_state']}。"
                f"同帧目标三维候选：{json.dumps(target_candidates, ensure_ascii=False)}。"
                "用中文简述画面证据。存在候选时报告坐标系与中心（米，保留三位小数），说明是否核验以及"
                "能否用于运动；没有候选时说明缺少三维定位并请求补充观测。"
                "仅请求观测或核验。若 usable_for_motion 为 false，明确不可用其规划运动。"
                "单幅彩色图与关节角不足以确认三维位置、可达性和碰撞余量。",
                schema, images=[jpeg],
            )
            trace["agent_decisions"].append(choice)
            trace["parsed_task"] = {"operation": "grasp_assessment", **params}
            trace["grasp_assessment"] = "insufficient_information"
            trace["localization"] = {
                "candidates": [{key: candidate[key] for key in
                                ("object_id", "frame_id", "center_base_xyz_m",
                                 "base_frame_verified", "usable_for_motion")}
                               for candidate in target_candidates],
                "motion_allowed_in_drill": False,
            }
            trace["missing_information"] = ["目标三维位姿与相机到机器人基座的标定",
                                            "夹爪接近路径的可达性与碰撞余量"]
            skill = Skill(choice["skill"])
            request = SkillRequest(uuid4().hex, skill, choice["object_id"],
                                   {"object_id": choice["object_id"]},
                                   {"read_only": True, "purpose": choice["next_step"]},
                                   snapshot.revision)
            trace["skill_calls"].append(asdict(request))
            trace["validation"] = {"schema": True, "skill_graph": skill in choices}
            result = MockExecutor(scene).execute(request.skill, request.parameters)
            trace["validation"]["executor_parameters"] = True
            trace["skill_results"].append({"simulated": True, **result})
            trace["final_result"] = "read_only_drill_complete"
            return trace
        scene = Scene(**snapshot.robot_state)
        goal = ask(
            f"解析中文放置任务。物体 {scene.objects}，容器 {scene.containers}。"
            f"仅支持 inside 关系，无法完成时选择 unsupported。指令：{instruction}",
            enum_object(object_id=[*scene.objects, "unsupported"],
                        destination_id=[*scene.containers, "unsupported"],
                        relation=["inside", "unsupported"]),
        )
        trace["parsed_task"] = goal
        if "unsupported" in goal.values():
            trace["final_result"] = "unsupported_task"
            return trace
        feedback = None
        failures = 0
        recovering = False
        for step in range(MAX_STEPS):
            observation = asdict(scene)
            trace["observations"].append(observation)
            choices = available(scene, goal)
            trace["skill_graph_state"].append([skill.value for skill in choices])
            choice = ask(
                f"选择机器人下一技能，尽快完成目标并 verify。目标：{goal}。"
                f"场景：{observation}。上一步反馈：{feedback}。"
                f"允许的技能：{[skill.value for skill in choices]}。"
                "可推进目标时优先推进，避免反复 observe、approach 或 move。",
                enum_object(skill=[skill.value for skill in choices]),
            )
            skill = Skill(choice["skill"])
            trace["agent_decisions"].append(choice)
            if recovering:
                trace["recovery_actions"][-1]["next_skill"] = skill.value
                recovering = False
            trace["skill_calls"].append({"step": step, "skill": skill.value, "params": goal})
            request = SkillRequest(uuid4().hex, skill, goal["object_id"], dict(goal),
                                   {}, snapshot.revision)
            trace["skill_calls"][-1]["request_id"] = request.request_id
            exchange = {"request_id": request.request_id, "expected_revision": snapshot.revision,
                        "events": ["submit"]}
            trace["communication"].append(exchange)
            try:
                status = bridge.submit(request, timeout=timeout)
            except (TimeoutError, ConnectionError):
                exchange["events"].extend(["response_unavailable", "status_query"])
                try:
                    status = bridge.status(request.request_id, timeout=timeout)
                except (TimeoutError, ConnectionError):
                    exchange["events"].append("status_unavailable")
                    trace["final_result"] = "execution_state_unknown"
                    break
            exchange.update(status=status.status, revision=status.revision,
                            timestamp=status.timestamp.isoformat(), error=status.error)
            if (status.request_id != request.request_id or
                    status.status not in {"completed", "rejected"} or
                    type(status.success) is not bool):
                trace["final_result"] = "execution_state_unknown"
                break
            result = {"ok": status.success, "error": status.error}
            snapshot = bridge.observe(timeout=timeout)
            scene = Scene(**snapshot.robot_state)
            trace["skill_results"].append(result)
            feedback = {"skill": skill.value, **result}
            if complete(scene, goal, skill, result):
                trace["final_result"] = "success"
                break
            if not result["ok"]:
                failures += 1
                recovery = recovery_feedback(result, failures)
                trace["failed_skill"] = skill.value
                trace["failure_type"] = recovery["failure_type"]
                trace["recovery_actions"].append(recovery)
                if not recovery["continue"]:
                    trace["final_result"] = "failure_budget_exhausted"
                    break
                feedback.update(recovery)
                recovering = True
    except (ValueError, OSError, KeyError) as error:
        trace["final_result"] = "agent_error"
        trace["error"] = str(error)
    finally:
        trace["task_state"] = asdict(scene) if scene is not None else None
        trace["total_duration"] = round(time.monotonic() - start, 3)
        log_dir.mkdir(parents=True, exist_ok=True)
        path = log_dir / f"{trace['run_id']}.json"
        path.write_text(json.dumps(trace, ensure_ascii=False, indent=2) + "\n")
    return trace


def run_grounded_easg(*, delta_tcp_m, client=None, decision=decide,
                      injected_reply=None, target_id="red_block"):
    """Run one grounded decision and conditionally request a local Mock preview."""
    client = client if client is not None else ObservationClient()
    original, image, payload = client.observe_grounded(timeout=5)
    bridge = MockGateway(approach_observation=original)
    if injected_reply is None:
        metadata = {**payload, "image": {
            key: value for key, value in payload["image"].items() if key != "data_base64"
        }}
        prompt = (
            f"判断能否沿 TCP 增量 {delta_tcp_m} 米接近目标 {target_id}。"
            "根据 D435 图像和观测选择 approach 或 observe，证据不足时选择 observe。"
            f"观测版本 {original.revision}。观测：{json.dumps(metadata, ensure_ascii=False)}"
        )
        reply, elapsed = decision(prompt, enum_object(next_skill=["approach", "observe"]),
                                  images=[image])
        raw_reply = json.dumps(reply, ensure_ascii=False)
    else:
        raw_reply = injected_reply
        reply = json.loads(raw_reply)
        elapsed = None
    if reply["next_skill"] == Skill.OBSERVE.value:
        return {
            "proposal": reply, "proposal_revision": original.revision, "next_skill": "observe",
            "inference_ms": elapsed, "rule_fallback": False, "mock_previews": 0,
            "real_robot_action_calls": 0,
        }
    trace = preview_easg_approach(
        raw_reply, bridge=bridge, delta_tcp_m=delta_tcp_m,
        refresh=lambda *, timeout: client.observe_grounded(timeout=timeout)[0],
        target_id=target_id, test_injection=injected_reply is not None,
    )
    return {**trace, "inference_ms": elapsed}


def preview_easg_approach(raw_reply, *, bridge, delta_tcp_m, refresh,
                          target_id="red_block", test_injection=False):
    """Bind an approach decision to its original Mock observation."""
    if not isinstance(bridge, MockGateway):
        raise ValueError("EASG preview requires a local MockGateway")
    reply = json.loads(raw_reply)
    if reply["next_skill"] != Skill.APPROACH.value:
        raise ValueError("Expected an approach decision")
    trace = bridge.preview_refreshed_approach(
        target_id, delta_tcp_m, refresh=refresh, timeout=5)
    return {
        **trace, "proposal": reply, "target_id": target_id, "delta_tcp_m": delta_tcp_m,
        "proposal_source": "test_injection" if test_injection else "model",
        "rule_fallback": False, "real_robot_action_calls": 0,
    }


def replay_easg_approach(raw_reply, *, bridge, delta_tcp_m, reconsider=None):
    """Replay a VLM decision against the local EASG Mock RobotBridge."""
    if not isinstance(bridge, MockGateway) or not bridge.easg_enabled:
        raise ValueError("EASG replay requires an observation-configured MockGateway")
    reply = json.loads(raw_reply)
    if reply["next_skill"] != Skill.APPROACH.value:
        raise ValueError("Expected an original approach decision")
    snapshot = bridge.observe(timeout=5)
    parameters = {"object_id": "red_block", "delta_tcp_m": delta_tcp_m}
    result = bridge.submit(
        SkillRequest(uuid4().hex, Skill.APPROACH, "red_block", parameters, {}, snapshot.revision),
        timeout=5,
    )
    trace = {"raw_model_reply": raw_reply, "approach": asdict(result)}
    if result.status == "rejected":
        feedback = {"skill": "approach", "status": result.status, "error": result.error}
        trace["agent_feedback"] = feedback
        # Read-only recovery policy when no second VLM call is supplied.
        choice = reconsider(feedback) if reconsider else Skill.OBSERVE.value
        trace["recovery"] = {
            "next_skill": choice,
            "source": "agent_reselection" if reconsider else "fixed_execution_policy",
            "performed": False,
        }
        if choice == Skill.OBSERVE.value:
            bridge.observe(timeout=5)
            trace["recovery"]["performed"] = True
    return trace


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("instruction")
    parser.add_argument("--fail-grasp-once", action="store_true")
    parser.add_argument("--lose-reply-once", action="store_true")
    parser.add_argument("--real-observation", action="store_true")
    parser.add_argument("--camera", choices=("d435", "d415"), default="d435")
    parser.add_argument("--backend", choices=("qwen", "deepseek", "gpt"), default="qwen")
    args = parser.parse_args()
    try:
        backend = {"deepseek": DeepSeekBackend, "gpt": GPTBackend, "qwen": QwenBackend}[args.backend]()
    except (ValueError, ImportError, OSError) as exc:
        parser.error(str(exc))
    result = run(args.instruction, fail_grasp_once=args.fail_grasp_once,
                 lose_reply_once=args.lose_reply_once, real_observation=args.real_observation,
                 camera=args.camera, decision=backend)
    print(json.dumps({key: result[key] for key in
                      ("run_id", "parsed_task", "final_result", "recovery_actions")},
                     ensure_ascii=False, indent=2))
    if args.real_observation:
        print(json.dumps({key: result.get(key) for key in
                          ("observe_ms", "inference_latency", "agent_decisions", "skill_calls",
                           "validation", "skill_results", "grasp_assessment", "localization",
                           "missing_information", "error")}, ensure_ascii=False, indent=2))
    return 0 if result["final_result"] in {"success", "read_only_drill_complete"} else 1


if __name__ == "__main__":
    raise SystemExit(main())

# Visual-task entry point reuses the same Skill Graph and RobotBridge contract.
from .visual_task import run_visual_task


def run_manipulation(task_session, *, max_decisions=20):
    """Run the explicitly assembled persistent lab task (no implicit hardware).

Unlike run()'s legacy MockGateway path, this accepts an already wired session,
so no real provider is silently replaced with a mock executor.
"""
    task_session.recover()
    return task_session.run(max_decisions=max_decisions)
