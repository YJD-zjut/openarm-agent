#!/usr/bin/env python3
"""Read-only comparison of a local IK goal, JTC reference and actual joints."""
import argparse
import json
from pathlib import Path
import sys
import time

import numpy as np
import rclpy
from rclpy.node import Node
from control_msgs.msg import JointTrajectoryControllerState, DynamicJointState
from sensor_msgs.msg import JointState

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/"src"))
from controllers.serial_chain_kinematics import SerialChainKinematics


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source=parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--plan", type=Path)
    source.add_argument("--current-reference", action="store_true",
                        help="Use first received controller reference; never sends a command")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--seconds", type=float, default=5)
    args = parser.parse_args()
    if args.output.exists() or not 1 <= args.seconds <= 15:
        parser.error("Choose new output and duration 1..15 seconds")
    plan = json.loads(args.plan.read_text()) if args.plan else None
    kin = SerialChainKinematics.from_urdf_file(ROOT/"generated/v10_bimanual_stock_gravity.urdf", "right")
    names = kin.joint_names
    latest = {}
    rclpy.init()
    node = Node("diagnose_local_joint_tracking_read_only")
    def on_state(msg):
        if all(n in msg.name for n in names):
            latest["state"] = msg
            latest["state_received"] = time.monotonic()
    def on_reference(msg):
        if all(n in msg.joint_names for n in names):
            latest["reference"] = [msg.reference.positions[msg.joint_names.index(n)] for n in names]
            latest["reference_received"] = time.monotonic()
            latest["reference_stamp"] = msg.header.stamp.sec+msg.header.stamp.nanosec*1e-9
    def on_dynamic(msg):
        result = {}
        for name, interfaces in zip(msg.joint_names, msg.interface_values):
            if name in names:
                result[name] = dict(zip(interfaces.interface_names, interfaces.values))
        latest["dynamic"] = result
        latest["dynamic_received"] = time.monotonic()
        latest["dynamic_stamp"] = msg.header.stamp.sec+msg.header.stamp.nanosec*1e-9
    node.create_subscription(JointState, "/joint_states", on_state, 10)
    node.create_subscription(JointTrajectoryControllerState, "/right_joint_trajectory_controller/controller_state", on_reference, 10)
    node.create_subscription(DynamicJointState, "/dynamic_joint_states", on_dynamic, 10)
    samples = []
    started = time.monotonic()
    next_sample = started
    try:
        while time.monotonic()-started < args.seconds:
            rclpy.spin_once(node, timeout_sec=.02)
            now = time.monotonic()
            if "state" not in latest or "reference" not in latest or now < next_sample:
                continue
            msg = latest["state"]
            stamp = msg.header.stamp.sec+msg.header.stamp.nanosec*1e-9
            ros_now = node.get_clock().now().nanoseconds*1e-9
            if now-latest["state_received"] > .25 or now-latest["reference_received"] > .25 or abs(ros_now-stamp) > .25 or abs(ros_now-latest["reference_stamp"]) > .25:
                raise RuntimeError("Stale actual/reference feedback")
            actual = [msg.position[msg.name.index(n)] for n in names]
            if not np.isfinite(actual+latest["reference"]).all():
                raise RuntimeError("Nonfinite actual/reference feedback")
            samples.append({"host_monotonic":now,"ros_timestamp":stamp,
                            "actual_rad":actual,
                            "reference_rad":list(latest["reference"]),
                            "reference_ros_timestamp":latest["reference_stamp"],
                            "actual_age_sec":now-latest["state_received"],
                            "reference_age_sec":now-latest["reference_received"],
                            "dynamic_ros_timestamp":latest.get("dynamic_stamp"),
                            "dynamic_age_sec":None if "dynamic_received" not in latest else now-latest["dynamic_received"],
                            "dynamic_source_age_sec":None if "dynamic_stamp" not in latest else ros_now-latest["dynamic_stamp"],
                            "dynamic":latest.get("dynamic",{})})
            next_sample = now+.05
        if len(samples) < 10:
            raise RuntimeError("Insufficient fresh feedback")
        goal = np.asarray(plan["goal_joints_rad"] if plan else samples[0]["reference_rad"])
        requested_xyz=np.asarray(plan["goal_xyz_absolute_m"] if plan else kin.forward(goal)[:3,3])
        q = np.asarray([s["actual_rad"] for s in samples])
        ref = np.asarray([s["reference_rad"] for s in samples])
        mean = q.mean(axis=0)
        xyz = np.array([kin.forward(values)[:3,3] for values in q])
        contributions = (kin.numerical_jacobian(goal)[:3]*(mean-goal)[None,:]*1000).T
        report = {"read_only":True,"source_plan":str(args.plan) if args.plan else None,
                  "reference_source":"plan" if plan else "first fresh controller reference",
                  "samples":samples,
                  "joint_names":names,"mean_actual_rad":mean.tolist(),
                  "mean_error_to_goal_deg":np.rad2deg(mean-goal).tolist(),
                  "joint_position_range_deg":np.rad2deg(np.ptp(q,axis=0)).tolist(),
                  "max_reference_vs_goal_deg":float(np.rad2deg(abs(ref-goal)).max()),
                  "actual_first_to_last_deg":np.rad2deg(q[-1]-q[0]).tolist(),
                  "model_tcp_first_to_last_mm":(1000*(xyz[-1]-xyz[0])).tolist(),
                  "model_tcp_range_mm":(1000*np.ptp(xyz,axis=0)).tolist(),
                  "linearized_per_joint_tcp_error_xyz_mm":contributions.tolist(),
                  "model_tcp_error_to_requested_xyz_mm":(1000*(kin.forward(mean)[:3,3]-requested_xyz)).tolist(),
                  "model_tcp_error_to_goal_fk_mm":(1000*(kin.forward(mean)[:3,3]-kin.forward(goal)[:3,3])).tolist()}
        args.output.write_text(json.dumps(report,indent=2))
        print(json.dumps({k:v for k,v in report.items() if k != "samples"},indent=2))
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == "__main__":
    main()
