#!/usr/bin/env python3
"""Read-only live screen for one retained-reference feedback step; never publish."""

import argparse
import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import PyKDL as kdl
import rclpy
from moveit_msgs.srv import GetStateValidity
from sensor_msgs.msg import JointState

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from alignment.retained_reference_step import plan_retained_step
from calibration.homing_hardware import make_gravity_chain
from controllers.serial_chain_kinematics import SerialChainKinematics
from screen_fixed_baseline_reentry import capture


def fresh_states(left, right, now):
    for side in (left, right):
        if now - side["capture_completed_monotonic"] > .2:
            raise RuntimeError("Captured state expired")
        if max(side["feedback_age_sec"]) > .15 or max(side["actual_span_rad"]) > .003:
            raise RuntimeError("Feedback stale or initial state moving")
    if right["command_age_sec"] is None or max(right["command_age_sec"]) > .15:
        raise RuntimeError("Retained right reference is stale")
    if right["states"] != [1] * 7 or left["states"] != [0] * 7:
        raise RuntimeError("Unexpected motor state")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dx-mm", type=int, choices=(-1, 1), required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    with ThreadPoolExecutor(max_workers=2) as pool:
        right_future = pool.submit(capture, "can0")
        left_future = pool.submit(capture, "can1")
        right, left = right_future.result(), left_future.result()
    fresh_states(left, right, time.monotonic())
    kin = SerialChainKinematics.from_urdf_file(
        ROOT / "generated/v10_bimanual_stock_gravity.urdf", "right")
    actual = np.asarray(right["actual_rad"])
    reference = np.asarray(right["command_rad"])
    pose = kin.forward(actual)
    goal = pose[:3, 3] + np.array([args.dx_mm / 1000, 0, 0])
    candidate = plan_retained_step(
        kin, actual, reference, reference, goal, pose[:3, :3],
        max_cartesian_step_m=.001, max_joint_step_rad=.012,
        max_total_joint_rad=.05, max_reference_error_rad=.06,
        min_progress_m=.0002)
    command = np.asarray(candidate["reference_command_rad"])
    delta = command - reference
    gravity_chain = make_gravity_chain(ROOT / "generated/v10_bimanual_stock_gravity.urdf")
    gravity = kdl.ChainDynParam(gravity_chain, kdl.Vector(0, 0, -9.81))
    caps = np.asarray([6., 6., 3.5, 3.5, 2., 1.5, 1.5])
    gravity_peak = np.zeros(7)
    invalid = []
    checks = 0
    rclpy.init()
    node = rclpy.create_node("screen_retained_feedback_step_readonly")
    try:
        topic = "/right_forward_position_controller/commands"
        if node.count_publishers(topic) != 0 or node.count_subscribers(topic) != 1:
            raise RuntimeError("Unexpected right position command publisher/subscriber")
        client = node.create_client(GetStateValidity, "/check_state_validity")
        if not client.wait_for_service(timeout_sec=5):
            raise RuntimeError("MoveIt state validity service unavailable")
        names = [f"openarm_{side}_joint{j}" for side in ("left", "right") for j in range(1, 8)]
        for seed_name, start in (("command", reference), ("actual_offset", actual)):
            for index, fraction in enumerate(np.linspace(0, 1, 21)):
                q = start + fraction * delta
                if not kin.within_limits(q, .02):
                    invalid.append({"seed": seed_name, "index": index, "reason": "joint_limit"})
                    continue
                qa, torques = kdl.JntArray(7), kdl.JntArray(7)
                for j, value in enumerate(q):
                    qa[j] = float(value)
                if gravity.JntToGravity(qa, torques) < 0:
                    raise RuntimeError("Gravity model calculation failed")
                gravity_peak = np.maximum(gravity_peak, np.abs([torques[j] * .75 for j in range(7)]))
                request = GetStateValidity.Request()
                request.group_name = "right_arm"
                request.robot_state.is_diff = False
                request.robot_state.joint_state = JointState(name=names, position=left["actual_rad"] + q.tolist())
                future = client.call_async(request)
                rclpy.spin_until_future_complete(node, future, timeout_sec=3)
                checks += 1
                if not future.done() or future.result() is None or not future.result().valid:
                    invalid.append({"seed": seed_name, "index": index, "reason": "invalid_or_timeout"})
    finally:
        node.destroy_node()
        rclpy.shutdown()
    report = {"offline_screen_only": True, "execution_allowed": False,
              "right": right, "left": left, "candidate": candidate,
              "requested_dx_mm": args.dx_mm, "model_checks": checks,
              "model_invalid": invalid, "gravity_requested_peak_abs_nm": gravity_peak.tolist(),
              "gravity_limits_nm": caps.tolist(),
              "gravity_no_clipping_predicted": bool(np.all(gravity_peak <= caps)),
              "limitations": "Model-only screen; no physical clearance, fresh image, actual response, or safe stop/hold verification"}
    with args.output.open("x") as output:
        json.dump(report, output, indent=2)
    print(json.dumps({k: v for k, v in report.items() if k not in ("right", "left", "candidate")}, indent=2))


if __name__ == "__main__":
    main()
