#!/usr/bin/env python3
"""Query MoveIt model validity only; no hardware, action client or publisher."""
import argparse
import copy
import hashlib
import json
from pathlib import Path
import sys
import time

import rclpy
from rclpy.node import Node
from moveit_msgs.srv import GetPlanningScene,GetStateValidity
from moveit_msgs.msg import PlanningSceneComponents
from rosidl_runtime_py.convert import message_to_ordereddict

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from scripts.analyze_restore_load_offline import dense_segments


def wait(node,future,seconds=5.):
    deadline = time.monotonic()+seconds
    while not future.done():
        if time.monotonic() >= deadline: raise TimeoutError("Model query timeout")
        rclpy.spin_once(node,timeout_sec=.02)
    return future.result()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--input",type=Path,required=True)
    p.add_argument("--output",type=Path,required=True)
    p.add_argument("--limit",type=int,default=8)
    args = p.parse_args()
    if args.output.exists() or not 1 <= args.limit <= 16:
        p.error("New output and limit1..16 required")
    data = json.loads(args.input.read_text())
    rclpy.init()
    node = Node("restore_model_collision_screen_only")
    scene_client = node.create_client(GetPlanningScene,"/get_planning_scene")
    validity = node.create_client(GetStateValidity,"/check_state_validity")
    result = {"model_only":True,"execution_authorized":False,
              "physical_environment_verified":False,"candidates":[],
              "input_sha256":hashlib.sha256(args.input.read_bytes()).hexdigest()}
    try:
        if not scene_client.wait_for_service(timeout_sec=5) or not validity.wait_for_service(timeout_sec=5):
            raise RuntimeError("MoveIt model services unavailable; do not start hardware")
        req = GetPlanningScene.Request()
        req.components.components = PlanningSceneComponents.ROBOT_STATE | PlanningSceneComponents.WORLD_OBJECT_GEOMETRY
        scene = wait(node,scene_client.call_async(req)).scene
        tables = [o for o in scene.world.collision_objects if o.id == "front_table"]
        if len(tables) != 1: raise RuntimeError("Required front_table missing")
        result["scene_world"] = message_to_ordereddict(scene.world)
        result["robot_state_snapshot"] = message_to_ordereddict(scene.robot_state)
        result["state_warning"] = "Cached model state, not fresh physical feedback; left arm/attachment geometry require new verification before any execution"
        state = copy.deepcopy(scene.robot_state)
        state.is_diff = False
        names = [f"openarm_right_joint{i}" for i in range(1,8)]
        finger = "openarm_right_finger_joint1"
        if not all(n in state.joint_state.name for n in names+[finger]):
            raise RuntimeError("Incomplete model joint state")
        total = time.monotonic()+120.
        for index,candidate in enumerate(data["candidates"][:args.limit]):
            sample = dense_segments(candidate["waypoints_rad"],.005)
            evidence = {"index":index,"strategy":candidate["strategy"],
                        "gravity_screen_passed":candidate["gravity_screen_passed"],
                        "peak_normalized_gravity":candidate["peak_normalized_gravity"],
                        "joint_margin_passed":candidate["joint_margin_passed"],"gripper_checks":[]}
            for opening in (0.,.04):
                check = {"finger_joint_m":opening,"checked_samples":0,"collision_free":True}
                for i,q in enumerate(sample):
                    if time.monotonic() >= total: raise TimeoutError("Model screen total budget exceeded")
                    request = GetStateValidity.Request()
                    request.group_name = "right_arm"
                    request.robot_state = copy.deepcopy(state)
                    js = request.robot_state.joint_state
                    for n,v in zip(names,q): js.position[js.name.index(n)] = float(v)
                    js.position[js.name.index(finger)] = opening
                    reply = wait(node,validity.call_async(request))
                    check["checked_samples"] += 1
                    if not reply.valid:
                        check.update(collision_free=False,first_invalid_sample=i,
                                     joints_rad=q.tolist(),contacts=[
                                         [c.contact_body_1,c.contact_body_2] for c in reply.contacts])
                        break
                evidence["gripper_checks"].append(check)
            evidence["model_joint_screen_passed"] = bool(candidate["gravity_screen_passed"] and
                candidate["joint_margin_passed"] and all(c["collision_free"] for c in evidence["gripper_checks"]))
            result["candidates"].append(evidence)
            print(json.dumps(evidence),flush=True)
        final_scene = wait(node,scene_client.call_async(req)).scene
        result["scene_world_unchanged"] = message_to_ordereddict(final_scene.world) == result["scene_world"]
        if not result["scene_world_unchanged"]:
            raise RuntimeError("Model world changed during screen; invalidate results")
        result["status"] = "complete"
    except Exception as exc:
        result["status"],result["error"] = "incomplete",str(exc)
        raise
    finally:
        with args.output.open("x") as f: json.dump(result,f,indent=2)
        node.destroy_node()
        rclpy.shutdown()


if __name__ == "__main__": main()
