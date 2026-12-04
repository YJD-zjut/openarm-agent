#!/usr/bin/env python3
"""Plan-only side lift and restoration to a recorded actual observation pose."""
import argparse
import copy
import json
from pathlib import Path
import sys
import time

import numpy as np
import rclpy
from scipy.spatial.transform import Rotation
from rclpy.action import ActionClient
from rclpy.node import Node
from sensor_msgs.msg import JointState
from moveit_msgs.action import MoveGroup
from moveit_msgs.msg import Constraints, JointConstraint, DisplayTrajectory, CollisionObject
from moveit_msgs.srv import GetStateValidity, GetPlanningScene

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from controllers.serial_chain_kinematics import SerialChainKinematics


def wait(node, future, timeout=30):
    deadline = time.monotonic()+timeout
    while not future.done() and time.monotonic() < deadline:
        rclpy.spin_once(node, timeout_sec=.05)
    if not future.done():
        raise TimeoutError("Plan-only request timed out")
    return future.result()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reference", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--from-established-side", action="store_true")
    parser.add_argument("--local-restore", action="store_true",
                        help="Restore only from a nearby observation posture")
    parser.add_argument("--from-low-side", action="store_true",
                        help="Plan directly from a measured low lateral clearance posture")
    parser.add_argument("--from-hanging", action="store_true",
                        help="Plan a table-checked route from near the hanging posture")
    parser.add_argument("--compact-side", action="store_true",
                        help="Use moderate lateral shoulder lift followed by elbow folding")
    parser.add_argument("--table-removed", action="store_true",
                        help="Plan directly with front_table removed in this request only; operator must clear table")
    args = parser.parse_args()
    if sum((args.local_restore,args.from_established_side,args.compact_side,args.from_low_side,args.from_hanging)) > 1:
        parser.error("Choose one restoration strategy")
    args.output.mkdir(parents=True, exist_ok=False)
    reference = json.loads(args.reference.read_text())
    target = [reference["state"]["joints_rad"][f"joint_{i}"] for i in range(1, 8)]
    kin = SerialChainKinematics.from_urdf_file(ROOT/"generated/v10_bimanual_stock_gravity.urdf", "right")
    names = kin.joint_names
    bounds = {n: [float(lo+.02), float(hi-.02)] for n, lo, hi in zip(names, kin.lower_bounds, kin.upper_bounds)}
    rclpy.init()
    node = Node("plan_restore_observation_via_side")
    latest = []
    node.create_subscription(JointState, "/joint_states", lambda msg: latest.append(msg), 10)
    try:
        deadline = time.monotonic()+5
        while not latest and time.monotonic() < deadline:
            rclpy.spin_once(node, timeout_sec=.1)
        if not latest:
            raise RuntimeError("No actual robot feedback")
        state = copy.deepcopy(latest[-1])
        finger = 'openarm_right_finger_joint1'
        if finger in state.name:
            state.position[state.name.index(finger)] = .044
        else:
            state.name.append(finger)
            state.position.append(.044)
            if state.velocity:
                state.velocity.append(0.)
            if state.effort:
                state.effort.append(0.)
        stamp = state.header.stamp.sec + state.header.stamp.nanosec*1e-9
        if abs(node.get_clock().now().nanoseconds*1e-9-stamp) > .5:
            raise RuntimeError("Stale robot feedback")
        current = [state.position[state.name.index(n)] for n in names]
        snapshot_path = ROOT / 'logs/fixed_grasp_open_continuous_screen_20261029.json'
        snapshot = json.loads(snapshot_path.read_text())
        if time.time() - snapshot_path.stat().st_mtime > 120:
            raise RuntimeError('Retained-reference snapshot is stale')
        if np.max(abs(np.asarray(current) - np.asarray(snapshot['actual_start_rad']))) >= .003:
            raise RuntimeError('Actual state changed since retained-reference snapshot')
        current = list(snapshot['command_start_rad'])
        for name, value in zip(names, current):
            state.position[state.name.index(name)] = value
        origin_tcp=kin.forward(current)
        if args.from_hanging and not (abs(current[0]) < .3 and abs(current[1]) < .25
                                     and abs(current[3]) < .3 and origin_tcp[0,3] < .1
                                     and origin_tcp[2,3] < .25):
            raise ValueError("Current feedback is not a near-hanging posture")
        if args.from_low_side and not (current[1] >= .5 and origin_tcp[1,3] <= -.45
                                      and origin_tcp[0,3] <= .08):
            raise ValueError("Current state is not outside the table at the low side")
        def check_local(values):
            pose=kin.forward(values)
            if (np.max(abs(np.asarray(values)-current)) > .04
                or np.linalg.norm(pose[:3,3]-origin_tcp[:3,3]) > .015
                or abs(pose[2,3]-origin_tcp[2,3]) > .004
                or Rotation.from_matrix(origin_tcp[:3,:3].T@pose[:3,:3]).magnitude() > np.deg2rad(2)):
                raise ValueError("Local restore path exceeds nearby posture envelope")
        if args.local_restore:
            check_local(target)
        if args.from_established_side:
            tcp = kin.forward(current)[:3,3]
            lateral = current[1] >= 1.1 and tcp[1] <= -.6
            high_folded_side = tcp[2] >= .55 and tcp[1] <= -.4
            if not (lateral or high_folded_side):
                raise ValueError("Actual state is not at an established side-clearance pose")
        side = list(current)
        side[1] = 1.5
        if max(abs(current[i]-side[i]) for i in [0,2,3,4,5,6]) > 1e-6:
            raise RuntimeError("Side goal unexpectedly changes other joints")
        client = ActionClient(node, MoveGroup, "/move_action")
        validity = node.create_client(GetStateValidity, "/check_state_validity")
        if not client.wait_for_server(timeout_sec=10) or not validity.wait_for_service(timeout_sec=5):
            raise RuntimeError("MoveIt unavailable")
        if args.from_low_side or args.from_hanging:
            scene_client=node.create_client(GetPlanningScene,"/get_planning_scene")
            if not scene_client.wait_for_service(timeout_sec=5):
                raise RuntimeError("Planning scene unavailable")
            scene_request=GetPlanningScene.Request()
            scene_request.components.components=16  # WORLD_OBJECT_GEOMETRY
            scene=wait(node,scene_client.call_async(scene_request),5).scene
            tables=[obj for obj in scene.world.collision_objects if obj.id == "front_table"]
            if len(tables) != 1 or not tables[0].primitives:
                raise RuntimeError("Required front_table collision geometry is missing")
            print(f"TABLE_SCENE {tables[0]}",flush=True)
        pub = node.create_publisher(DisplayTrajectory, "/display_planned_path", 10)
        if args.table_removed or args.from_established_side or args.local_restore or args.from_low_side or args.from_hanging:
            goals = (("restore_observation", target),)
        elif args.compact_side:
            moderate = list(current)
            moderate[1] = .65
            folded = list(current)
            folded[1], folded[3] = 1.15, 1.35
            goals = (("side_lift", moderate), ("side_fold_raise", folded), ("restore_observation", target))
        else:
            goals = (("side_lift", side), ("restore_observation", target))
        for index, (label, goal_joints) in enumerate(goals):
            if not kin.within_limits(goal_joints, margin=.02):
                raise ValueError("Goal violates joint margin")
            goal = MoveGroup.Goal()
            goal.planning_options.plan_only = True
            if args.table_removed:
                scene_diff = goal.planning_options.planning_scene_diff
                scene_diff.is_diff = True
                scene_diff.robot_state.is_diff = True
                removed = CollisionObject()
                removed.id = "front_table"
                removed.operation = CollisionObject.REMOVE
                scene_diff.world.collision_objects.append(removed)
            request = goal.request
            request.group_name = "right_arm"
            request.start_state.joint_state = state
            request.start_state.is_diff = False
            request.allowed_planning_time = 10.
            request.num_planning_attempts = 10
            request.max_velocity_scaling_factor = .15
            request.max_acceleration_scaling_factor = .1
            constraints = Constraints()
            for n, value in zip(names, goal_joints):
                constraints.joint_constraints.append(JointConstraint(joint_name=n, position=float(value),
                    tolerance_above=.002, tolerance_below=.002, weight=1.))
            request.goal_constraints = [constraints]
            handle = wait(node, client.send_goal_async(goal), 10)
            if not handle.accepted:
                raise RuntimeError("Planning rejected")
            result = wait(node, handle.get_result_async()).result
            if result.error_code.val != 1:
                raise RuntimeError(f"{label} planning failed: {result.error_code.val}")
            trajectory = result.planned_trajectory.joint_trajectory
            order = [trajectory.joint_names.index(n) for n in names]
            points = []
            for point in trajectory.points:
                values = [float(point.positions[i]) for i in order]
                t = point.time_from_start.sec+point.time_from_start.nanosec*1e-9
                points.append({"positions_rad": values, "time_from_start_sec": t})
            if len(points) < 2:
                raise RuntimeError("Empty plan")
            if args.table_removed or args.local_restore or args.from_low_side or args.from_hanging:
                # Densify before checking; do not accept a distant MoveIt detour.
                dense=[]
                previous=np.asarray(current)
                for point in points:
                    endpoint=np.asarray(point["positions_rad"])
                    count=max(1,int(np.ceil(np.max(abs(endpoint-previous))/.001)))
                    dense.extend((previous+(endpoint-previous)*i/count).tolist()
                                 for i in range(1,count+1))
                    previous=endpoint
                if args.local_restore:
                    for values in dense:
                        check_local(values)
            else:
                dense=[point["positions_rad"] for point in points]
            # Check the path using full left-arm feedback.
            for values in dense:
                check = GetStateValidity.Request()
                check.robot_state.joint_state = copy.deepcopy(state)
                check.robot_state.is_diff = False
                check.group_name = "right_arm"
                for n, value in zip(names, values):
                    check.robot_state.joint_state.position[state.name.index(n)] = value
                valid = wait(node, validity.call_async(check), 5)
                if not valid.valid:
                    contacts = [(c.contact_body_1,c.contact_body_2) for c in valid.contacts]
                    # The service uses the unchanged global world. The planner
                    # checks the entire path against its request-local world.
                    table_only = bool(contacts) and all("front_table" in pair for pair in contacts)
                    if not (args.table_removed and table_only):
                        raise RuntimeError(f"{label} collision: {contacts}")
            endpoint = points[-1]["positions_rad"]
            payload = {"arm_side":"right", "plan_only":True, "joint_names":names,
                "target_link":"openarm_right_hand_tcp", "joint_goal_bounds_rad":bounds,
                "points":points, "target_xyz_m":kin.forward(endpoint)[:3,3].tolist(),
                "source_reference":str(args.reference), "moveit_scene_path_check":True,
                "table_removed_request_only":args.table_removed,
                "execution_authorized":False,
                "physical_environment_verified":False, "physical_execution_started":False}
            path = args.output/f"{index+1:02d}_{label}.json"
            path.write_text(json.dumps(payload, indent=2))
            display = DisplayTrajectory()
            display.trajectory_start = result.trajectory_start
            display.trajectory = [result.planned_trajectory]
            for _ in range(3):
                pub.publish(display)
                rclpy.spin_once(node, timeout_sec=.1)
            print(f"PLAN_ONLY {path}: {len(points)} points, {points[-1]['time_from_start_sec']:.2f}s", flush=True)
            for n, value in zip(names, endpoint):
                state.position[state.name.index(n)] = value
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == "__main__":
    main()
