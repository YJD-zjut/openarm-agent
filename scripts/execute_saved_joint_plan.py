#!/usr/bin/env python3
"""Execute an already reviewed right-arm plan without invoking a new planner."""

import argparse
import json
import math
import time
import sys
from pathlib import Path

import rclpy
from builtin_interfaces.msg import Duration
from control_msgs.action import FollowJointTrajectory
from control_msgs.msg import JointTolerance, JointTrajectoryControllerState, DynamicJointState
from rclpy.action import ActionClient
from rclpy.node import Node
from sensor_msgs.msg import JointState
from trajectory_msgs.msg import JointTrajectory, JointTrajectoryPoint


JOINTS = [f"openarm_right_joint{i}" for i in range(1, 8)]
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))


def load_plan(path):
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if data.get("arm_side") != "right" or data.get("plan_only") is not True:
        raise ValueError("Expected a right-arm plan-only trajectory")
    if data.get("joint_names") != JOINTS:
        raise ValueError("Unexpected joint names or order")
    points = data.get("points")
    if not isinstance(points, list) or len(points) < 2:
        raise ValueError("Trajectory must contain at least two points")
    last_time = -1.0
    last_positions = None
    for point in points:
        positions = point["positions_rad"]
        t = float(point["time_from_start_sec"])
        if len(positions) != 7 or not all(math.isfinite(float(q)) for q in positions):
            raise ValueError("Invalid joint positions")
        if not math.isfinite(t) or t <= last_time:
            raise ValueError("Trajectory time must increase strictly")
        if last_positions is not None and max(abs(a - b) for a, b in zip(positions, last_positions)) > 0.18:
            raise ValueError("Joint step exceeds 0.18 rad; path needs review")
        last_time = t
        last_positions = positions
    if last_time > 30.0:
        raise ValueError("Trajectory duration exceeds 30 s before retiming")
    from controllers.arrival_check import validate_goal_margin_path
    validate_goal_margin_path(JOINTS, points, data.get("joint_goal_bounds_rad"))
    return data


def to_duration(seconds):
    whole = int(seconds)
    return Duration(sec=whole, nanosec=round((seconds - whole) * 1e9))


class SavedPlanExecutor(Node):
    def __init__(self, log_output=None):
        super().__init__("execute_saved_joint_plan")
        self.log_output = log_output
        self.log_start = time.monotonic()
        self.next_sample = self.log_start
        self.phase = "preflight"
        self.samples = []
        self.events = []
        self.positions = None
        self.velocities = None
        self.efforts = None
        self.reference = None
        self.integral_torques = None
        self.state_stamp = 0.0
        self.create_subscription(JointState, "/joint_states", self.on_state, 10)
        self.create_subscription(
            JointTrajectoryControllerState,
            "/right_joint_trajectory_controller/controller_state",
            self.on_controller_state, 10,
        )
        self.client = ActionClient(
            self, FollowJointTrajectory,
            "/right_joint_trajectory_controller/follow_joint_trajectory",
        )
        self.create_subscription(DynamicJointState, "/dynamic_joint_states", self.on_dynamic_state, 10)

    def on_dynamic_state(self, msg):
        by_name = {name: value for name, value in zip(msg.joint_names, msg.interface_values)}
        values = []
        for name in JOINTS:
            interfaces = by_name.get(name)
            if interfaces is None or "integral_torque" not in interfaces.interface_names:
                self.integral_torques = None
                return
            values.append(interfaces.values[interfaces.interface_names.index("integral_torque")])
        self.integral_torques = values

    def on_state(self, msg):
        if not all(name in msg.name for name in JOINTS):
            return
        indices = [msg.name.index(name) for name in JOINTS]
        self.positions = [float(msg.position[i]) for i in indices]
        self.velocities = [float(msg.velocity[i]) for i in indices] if len(msg.velocity) == len(msg.name) else None
        self.efforts = [float(msg.effort[i]) for i in indices] if len(msg.effort) == len(msg.name) else None
        self.state_stamp = time.monotonic()
        if self.log_output is not None and self.state_stamp >= self.next_sample:
            self.samples.append({
                "t_sec": self.state_stamp - self.log_start,
                "phase": self.phase,
                "actual_rad": list(self.positions),
                "reference_rad": list(self.reference) if self.reference is not None else None,
                "effort_nm": list(self.efforts) if self.efforts is not None else None,
                "integral_torque_nm": list(self.integral_torques) if self.integral_torques is not None else None,
            })
            self.next_sample = self.state_stamp + 0.05

    def on_controller_state(self, msg):
        if list(msg.joint_names) == JOINTS and len(msg.reference.positions) == 7:
            self.reference = list(msg.reference.positions)

    def event(self, name, **details):
        self.events.append({"t_sec": time.monotonic() - self.log_start, "name": name, **details})

    def write_log(self):
        if self.log_output is None:
            return
        self.log_output.parent.mkdir(parents=True, exist_ok=True)
        self.log_output.write_text(json.dumps({
            "joint_names": JOINTS,
            "events": self.events,
            "samples": self.samples,
        }, indent=2) + "\n", encoding="utf-8")

    def await_state(self, timeout=5.0):
        deadline = time.monotonic() + timeout
        while rclpy.ok() and time.monotonic() < deadline:
            rclpy.spin_once(self, timeout_sec=0.1)
            if self.positions is not None and time.monotonic() - self.state_stamp < 0.5:
                return
        raise RuntimeError("No fresh right joint state")

    def execute(self, plan, duration, arrival_check, settle_timeout=30.0, stable_duration=3.0):
        if not self.client.wait_for_server(timeout_sec=5.0):
            raise RuntimeError("Right JTC action server unavailable")
        self.await_state()
        start = plan["points"][0]["positions_rad"]
        start_error = max(abs(a - b) for a, b in zip(start, self.positions))
        if start_error > 0.02:
            raise RuntimeError(f"Stale plan: joint start error {math.degrees(start_error):.2f} deg")
        if self.velocities is None or max(abs(v) for v in self.velocities) > 0.05:
            raise RuntimeError("Right arm is moving or joint velocity unavailable")

        original_duration = plan["points"][-1]["time_from_start_sec"]
        scale = max(1.0, duration / original_duration)
        trajectory = JointTrajectory()
        trajectory.joint_names = JOINTS
        for saved in plan["points"]:
            point = JointTrajectoryPoint()
            point.positions = [float(q) for q in saved["positions_rad"]]
            point.time_from_start = to_duration(saved["time_from_start_sec"] * scale)
            trajectory.points.append(point)
        hold = JointTrajectoryPoint()
        hold.positions = list(trajectory.points[-1].positions)
        hold.velocities = [0.0] * 7
        hold.time_from_start = to_duration(original_duration * scale + 6.0)
        trajectory.points.append(hold)

        goal = FollowJointTrajectory.Goal()
        goal.trajectory = trajectory
        goal.goal_time_tolerance = Duration(sec=24)
        goal.goal_tolerance = [
            JointTolerance(name=name, position=0.06, velocity=0.08)
            for name in JOINTS
        ]
        self.get_logger().info(
            f"Executing exact saved plan: {len(plan['points'])} points, "
            f"{original_duration * scale:.1f}s motion + 6.0s hold; "
            f"start error {math.degrees(start_error):.2f} deg"
        )
        self.event("goal_sent", duration_sec=original_duration * scale)
        self.phase = "trajectory"
        send = self.client.send_goal_async(goal)
        rclpy.spin_until_future_complete(self, send, timeout_sec=5.0)
        if not send.done() or not send.result().accepted:
            raise RuntimeError("Right JTC rejected trajectory")
        handle = send.result()
        result = handle.get_result_async()
        deadline = time.monotonic() + original_duration * scale + 36.0
        while rclpy.ok() and not result.done() and time.monotonic() < deadline:
            rclpy.spin_once(self, timeout_sec=0.1)
            if time.monotonic() - self.state_stamp > 0.5:
                handle.cancel_goal_async()
                raise RuntimeError("Joint state lost during motion; goal canceled")
        if not result.done():
            handle.cancel_goal_async()
            raise RuntimeError("Trajectory timed out; goal canceled")
        response = result.result().result
        self.event("goal_result", error_code=response.error_code,
                   error_string=response.error_string, actual_rad=list(self.positions))
        self.phase = "post_result"
        if self.log_output is not None:
            post_deadline = time.monotonic() + 12.0
            while rclpy.ok() and time.monotonic() < post_deadline:
                rclpy.spin_once(self, timeout_sec=0.05)
            self.event("post_result_end", actual_rad=list(self.positions))
        if response.error_code != response.SUCCESSFUL:
            raise RuntimeError(f"JTC failed: {response.error_code} {response.error_string}")
        from controllers.arrival_check import StableArrival
        stable = StableArrival(stable_duration)
        self.phase = "settling"
        self.event("settling_started")
        deadline = time.monotonic() + settle_timeout
        arrived = False
        while rclpy.ok() and time.monotonic() < deadline:
            rclpy.spin_once(self, timeout_sec=0.05)
            now = time.monotonic()
            if now - self.state_stamp > 0.5:
                raise RuntimeError("Feedback lost during arrival wait")
            assessment = arrival_check(self.positions)
            stationary = self.velocities is not None and max(abs(v) for v in self.velocities) <= 0.05
            if stable.update(assessment["passed"] and stationary, now):
                arrived = True
                break
        endpoint_error = max(abs(a - b) for a, b in zip(plan["points"][-1]["positions_rad"], self.positions))
        assessment = arrival_check(self.positions)
        self.event("arrival_check", stable=arrived, **assessment)
        if not arrived:
            raise RuntimeError(f"JTC finished but TCP arrival failed: {assessment}; do not descend or close")
        if endpoint_error > 0.06:
            raise RuntimeError(f"Endpoint joint error {math.degrees(endpoint_error):.2f} deg")
        self.get_logger().info(f"Saved plan completed; endpoint error {math.degrees(endpoint_error):.2f} deg")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plan", type=Path)
    parser.add_argument("--execute", action="store_true", help="Required to send physical motion")
    parser.add_argument("--duration", type=float, default=24.0)
    parser.add_argument("--urdf", type=Path, default=Path("/home/yjd/openarm_ws/generated/v10_bimanual.urdf"))
    parser.add_argument("--arrival-tolerance-mm", type=float, default=3.0)
    parser.add_argument("--arrival-rotation-deg", type=float, default=2.0)
    parser.add_argument("--settle-timeout-sec", type=float, default=30.0)
    parser.add_argument("--stable-duration-sec", type=float, default=3.0)
    parser.add_argument("--log-output", type=Path, help="Record controller reference and measured joints through the result and 12-second hold")
    args = parser.parse_args()
    if not all(math.isfinite(v) for v in [args.settle_timeout_sec, args.stable_duration_sec]) or not 1 <= args.stable_duration_sec <= args.settle_timeout_sec <= 120:
        parser.error("Require 1 <= stable duration <= settling timeout <= 120 seconds")
    plan = load_plan(args.plan)
    from controllers.arrival_check import assess_arrival
    from controllers.serial_chain_kinematics import SerialChainKinematics
    if plan.get("target_link") != "openarm_right_hand_tcp":
        parser.error("TCP arrival check requires openarm_right_hand_tcp target")
    kin = SerialChainKinematics.from_urdf_file(args.urdf, "right")
    endpoint = plan["points"][-1]["positions_rad"]
    def arrival_check(actual):
        return assess_arrival(kin, endpoint, actual, plan.get("target_xyz_m"),
                              args.arrival_tolerance_mm / 1000, args.arrival_rotation_deg)
    planned_arrival = arrival_check(endpoint)
    if not planned_arrival["passed"]:
        parser.error(f"Plan endpoint does not meet requested TCP position: {planned_arrival}")
    if not 16.0 <= args.duration <= 60.0:
        parser.error("--duration must be between 16 and 60 seconds")
    if not args.execute:
        print(f"Validated {len(plan['points'])} points; no motion sent (missing --execute)")
        return
    parser.error("Physical saved-plan execution suspended: cancellation/load-support handoff is not hardware-validated; no motion sent")
    rclpy.init()
    node = SavedPlanExecutor(args.log_output)
    try:
        node.execute(plan, args.duration, arrival_check, args.settle_timeout_sec, args.stable_duration_sec)
    finally:
        node.write_log()
        node.destroy_node()
        rclpy.shutdown()


if __name__ == "__main__":
    main()
