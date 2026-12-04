#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import math
import shlex
import subprocess
import sys
import time
from pathlib import Path

import rclpy
import yaml
from builtin_interfaces.msg import Duration
from control_msgs.action import FollowJointTrajectory
from control_msgs.msg import JointTolerance
from rclpy.action import ActionClient
from rclpy.node import Node
from sensor_msgs.msg import JointState
from moveit_msgs.action import ExecuteTrajectory, MoveGroup
from geometry_msgs.msg import Pose
from moveit_msgs.msg import CollisionObject, Constraints, JointConstraint, PlanningScene, RobotState
from moveit_msgs.srv import ApplyPlanningScene
from shape_msgs.msg import SolidPrimitive


REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "src"))


def load_ready_joints(path: Path, point_name: str) -> list[float]:
    data = yaml.safe_load(path.read_text())
    point = data["teaching_points"]["points"][point_name]["joints_rad"]
    return [float(point[f"joint_{idx}"]) for idx in range(1, 8)]


def clearance_waypoints(
    current: list[float],
    ready: list[float],
    side: str,
    outward: list[float] | None = None,
) -> list[list[float]]:
    lift = list(current)
    lift[1] = max(current[1], 0.62)
    lift[3] = max(current[3], 1.35)
    lift[5] = max(current[5], 0.45)

    if outward is not None:
        side_waypoint = list(outward)
    else:
        side_waypoint = list(lift)
        # Joint-1 signs are mirrored by the physical arm installation.
        sign = -1.0 if side == "right" else 1.0
        side_waypoint[0] = sign * 0.75
        side_waypoint[1] = max(lift[1], 0.70)
        side_waypoint[2] = lift[2]
        side_waypoint[3] = max(lift[3], 1.35)
        side_waypoint[4] = ready[4]
        side_waypoint[5] = max(lift[5], 0.50)
        side_waypoint[6] = ready[6]
    return [lift, side_waypoint, ready]


def direct_ready_waypoints(_current: list[float], ready: list[float]) -> list[list[float]]:
    return [ready]


def run_lift_tcp_first(args: argparse.Namespace) -> None:
    if not args.execute or not args.lift_tcp_first:
        return
    cmd = [
        "/usr/bin/python3",
        str(REPO_ROOT / "scripts" / "move_tcp_vertical_cartesian.py"),
        "--arm-side",
        args.arm_side,
        "--frame-id",
        args.frame_id,
        "--target-link",
        args.target_link or f"openarm_{args.arm_side}_hand_tcp",
        "--target-z",
        f"{args.lift_target_z:.6f}",
        "--direction",
        "up",
        "--max-step",
        f"{args.lift_max_step:.6f}",
        "--jump-threshold",
        f"{args.lift_jump_threshold:.6f}",
        "--min-fraction",
        f"{args.lift_min_fraction:.6f}",
        "--speed",
        f"{args.lift_speed:.6f}",
        "--execute",
        "--allow-execute",
    ]
    print("Lift TCP first:", " ".join(shlex.quote(part) for part in cmd), flush=True)
    subprocess.run(cmd, check=True)


def _duration_to_sec(duration_msg) -> float:
    return float(duration_msg.sec) + float(duration_msg.nanosec) * 1e-9


def _set_duration_from_sec(duration_msg, seconds: float) -> None:
    seconds = max(0.0, float(seconds))
    whole = int(seconds)
    duration_msg.sec = whole
    duration_msg.nanosec = int(round((seconds - whole) * 1e9))
    if duration_msg.nanosec >= 1_000_000_000:
        duration_msg.sec += 1
        duration_msg.nanosec -= 1_000_000_000


class ReadyViaSide(Node):
    def __init__(
        self,
        arm_side: str,
        waypoint: list[float],
        ready: list[float],
        execute: bool,
        duration_per_segment: float,
        plan_only: bool,
        plan_output: Path | None = None,
    ) -> None:
        super().__init__("moveit_ready_via_side")
        self.arm_side = arm_side
        self.joint_names = [
            f"openarm_{arm_side}_joint1",
            f"openarm_{arm_side}_joint2",
            f"openarm_{arm_side}_joint3",
            f"openarm_{arm_side}_joint4",
            f"openarm_{arm_side}_joint5",
            f"openarm_{arm_side}_joint6",
            f"openarm_{arm_side}_joint7",
        ]
        action_name = "/move_action"
        execute_action_name = "/execute_trajectory"
        trajectory_action_name = f"/{arm_side}_joint_trajectory_controller/follow_joint_trajectory"
        self.client = ActionClient(self, MoveGroup, action_name)
        self.execute_client = ActionClient(self, ExecuteTrajectory, execute_action_name)
        self.trajectory_client = ActionClient(self, FollowJointTrajectory, trajectory_action_name)
        self.scene_client = self.create_client(ApplyPlanningScene, "/apply_planning_scene")
        self.current: list[float] | None = None
        self.create_subscription(JointState, "/joint_states", self._on_joint_state, 10)
        self.waypoint = waypoint
        self.ready = ready
        self.execute = execute
        self.duration_per_segment = duration_per_segment
        self.plan_only = plan_only
        self.plan_output = plan_output
        self.result_received = False
        self.success = False
        self._phase = "waypoint"
        self._targets: list[tuple[str, list[float]]] = []
        self._target_index = 0
        self._plan_only_next_start: list[float] | None = None
        self._execute_started_at: float | None = None

        self.get_logger().info(f"Waiting for MoveIt action: {action_name}")
        if not self.client.wait_for_server(timeout_sec=10.0):
            raise RuntimeError(
                f"Cannot connect to {action_name}. Start bringup with joint_trajectory_controller "
                "and moveit_existing_bringup.launch.py."
            )
        self.get_logger().info(f"Waiting for MoveIt execute action: {execute_action_name}")
        if not self.execute_client.wait_for_server(timeout_sec=10.0):
            raise RuntimeError(f"Cannot connect to {execute_action_name}. Make sure move_group is running.")
        self.get_logger().info(f"Waiting for trajectory controller action: {trajectory_action_name}")
        if not self.trajectory_client.wait_for_server(timeout_sec=10.0):
            raise RuntimeError(f"Cannot connect to {trajectory_action_name}. Make sure bringup is running.")

    def apply_front_table(self, remove: bool) -> bool:
        helper = Path("/home/yjd/openarm_ws/src/openarm_teleop/script/add_table_scene.py")
        activate = Path("/home/yjd/openarm_ws/scripts/activate_openarm_ws.sh")
        cmd = [
            "/usr/bin/python3",
            str(helper),
            "--frame-id",
            "openarm_body_link0",
            "--object-id",
            "front_table",
            "--length",
            "0.70",
            "--width",
            "0.85",
            "--height",
            "0.31",
            "--front-offset-x",
            "0.12",
            "--center-y",
            "0.0",
            "--floor-z",
            "0.0",
        ]
        if remove:
            cmd.append("--remove")
        shell_cmd = (
            f"source {shlex.quote(str(activate))} >/dev/null && "
            + " ".join(shlex.quote(part) for part in cmd)
        )
        action = "Removed" if remove else "Restored"
        for attempt in range(1, 4):
            result = subprocess.run(["bash", "-lc", shell_cmd], capture_output=True, text=True)
            if result.returncode == 0:
                self.get_logger().info(f"{action} front_table planning-scene object")
                return True
            self.get_logger().warn(
                f"Attempt {attempt}/3 failed to {'remove' if remove else 'restore'} front_table "
                f"(rc={result.returncode}): {result.stderr.strip() or result.stdout.strip()}"
            )
            time.sleep(0.3)
        self.get_logger().warn(
            f"Failed to {'remove' if remove else 'restore'} front_table after all retries."
        )
        return False

    def _on_joint_state(self, msg: JointState) -> None:
        positions = []
        for name in self.joint_names:
            try:
                positions.append(float(msg.position[msg.name.index(name)]))
            except ValueError:
                return
        self.current = positions

    def wait_for_current(self, timeout_sec: float = 3.0) -> list[float]:
        deadline = time.monotonic() + timeout_sec
        while rclpy.ok() and time.monotonic() < deadline:
            rclpy.spin_once(self, timeout_sec=0.1)
            if self.current is not None:
                return list(self.current)
        raise RuntimeError("Timed out waiting for /joint_states.")

    def wait_for_target_reached(
        self,
        target: list[float],
        tolerance: float = 0.06,
        timeout_sec: float = 4.0,
    ) -> bool:
        deadline = time.monotonic() + timeout_sec
        while rclpy.ok() and time.monotonic() < deadline:
            rclpy.spin_once(self, timeout_sec=0.1)
            if self.current is None:
                continue
            max_error = max(abs(a - b) for a, b in zip(self.current, target))
            if max_error <= tolerance:
                return True
        if self.current is not None:
            max_error = max(abs(a - b) for a, b in zip(self.current, target))
            self.get_logger().warn(
                f"{self._phase} did not settle within {math.degrees(tolerance):.1f} deg; "
                f"current max error {math.degrees(max_error):.1f} deg"
            )
        return False

    def print_summary(self, current: list[float]) -> None:
        print("Current deg :", [round(math.degrees(v), 1) for v in current])
        if self._targets:
            for phase, target in self._targets:
                print(f"{phase.title()} deg:", [round(math.degrees(v), 1) for v in target])
        else:
            print("Waypoint deg:", [round(math.degrees(v), 1) for v in self.waypoint])
        print("Ready deg   :", [round(math.degrees(v), 1) for v in self.ready])
        first_target = self._targets[0][1] if self._targets else self.waypoint
        max_delta = max(abs(a - b) for a, b in zip(current, first_target))
        print(f"Max first-segment joint delta: {math.degrees(max_delta):.1f} deg")

    def send(self) -> None:
        current = self.wait_for_current()
        if not self._targets:
            self._targets = [
                (f"waypoint_{idx + 1}", target)
                for idx, target in enumerate(clearance_waypoints(current, self.ready, "right"))
            ]
        self.print_summary(current)
        if not self.execute:
            print("Plan-only mode: asking MoveIt to plan all clearance segments without executing.")
            self._target_index = 0
            self._plan_only_next_start = current
            self._send_moveit_goal(
                self._targets[0][1],
                phase=self._targets[0][0],
                start_state=current,
            )
            return
        self._target_index = 0
        self._send_moveit_goal(self._targets[0][1], phase=self._targets[0][0])

    def _send_moveit_goal(
        self,
        target: list[float],
        phase: str,
        start_state: list[float] | None = None,
    ) -> None:
        self._phase = phase
        goal = MoveGroup.Goal()
        goal.request.group_name = f"{self.arm_side}_arm"
        if start_state is not None:
            robot_state = RobotState()
            robot_state.joint_state.name = list(self.joint_names)
            robot_state.joint_state.position = [float(v) for v in start_state]
            robot_state.is_diff = False
            goal.request.start_state = robot_state
        constraints = Constraints()
        constraints.name = phase
        for joint_name, position in zip(self.joint_names, target):
            joint_constraint = JointConstraint()
            joint_constraint.joint_name = joint_name
            joint_constraint.position = float(position)
            joint_constraint.tolerance_above = 0.02
            joint_constraint.tolerance_below = 0.02
            joint_constraint.weight = 1.0
            constraints.joint_constraints.append(joint_constraint)
        goal.request.goal_constraints = [constraints]
        goal.request.num_planning_attempts = 20
        goal.request.allowed_planning_time = 10.0
        goal.request.max_velocity_scaling_factor = 0.15
        goal.request.max_acceleration_scaling_factor = 0.10
        goal.planning_options.plan_only = True
        goal.planning_options.look_around = True
        goal.planning_options.look_around_attempts = 3
        self.get_logger().info(
            f"Sending MoveIt {phase} planning goal, move_group_plan_only=True, execute_after_plan={self.execute}"
        )
        future = self.client.send_goal_async(goal)
        future.add_done_callback(self._on_goal_response)

    def _on_goal_response(self, future) -> None:
        goal_handle = future.result()
        if not goal_handle.accepted:
            self.get_logger().error("Trajectory goal rejected")
            self.result_received = True
            return
        goal_handle.get_result_async().add_done_callback(self._on_result)

    def _on_result(self, future) -> None:
        result = future.result().result
        ok = result.error_code.val == result.error_code.SUCCESS
        if ok:
            points = result.planned_trajectory.joint_trajectory.points
            self.get_logger().info(
                f"MoveIt {self._phase} plan succeeded with {len(points)} trajectory points"
            )
            if self.plan_output is not None and not self.execute:
                trajectory = result.planned_trajectory.joint_trajectory
                output = self.plan_output
                if len(self._targets) > 1:
                    output = output.with_name(f"{output.stem}_{self._phase}{output.suffix}")
                output.parent.mkdir(parents=True, exist_ok=True)
                from controllers.serial_chain_kinematics import SerialChainKinematics
                kin = SerialChainKinematics.from_urdf_file(
                    "/home/yjd/openarm_ws/generated/v10_bimanual.urdf", self.arm_side)
                endpoint_xyz = kin.forward(trajectory.points[-1].positions)[:3, 3].tolist()
                output.write_text(json.dumps({
                    "arm_side": self.arm_side,
                    "phase": self._phase,
                    "plan_only": True,
                    "target_link": f"openarm_{self.arm_side}_hand_tcp",
                    "target_xyz_m": endpoint_xyz,
                    "target_provenance": "FK of joint-space endpoint",
                    "joint_names": list(trajectory.joint_names),
                    "points": [{"positions_rad": list(point.positions),
                                "time_from_start_sec": _duration_to_sec(point.time_from_start)}
                               for point in points],
                }, indent=2) + "\n", encoding="utf-8")
                self.get_logger().info(f"Saved plan-only trajectory to {output}")
            if self.execute:
                self._execute_planned_trajectory(result.planned_trajectory)
                return
            if self._target_index + 1 < len(self._targets):
                self._plan_only_next_start = self._targets[self._target_index][1]
                self._target_index += 1
                next_phase, next_target = self._targets[self._target_index]
                self._send_moveit_goal(
                    next_target,
                    phase=next_phase,
                    start_state=self._plan_only_next_start,
                )
                return
            self.success = True
        else:
            self.get_logger().error(f"MoveIt {self._phase} goal failed: error_code={result.error_code.val}")
            self.success = False
        self.result_received = True

    def _execute_planned_trajectory(self, trajectory) -> None:
        self._stretch_trajectory_timing(trajectory)
        if not self._verify_start_matches_current(trajectory.joint_trajectory):
            self.success = False
            self.result_received = True
            return
        goal = FollowJointTrajectory.Goal()
        goal.trajectory = trajectory.joint_trajectory
        self._append_final_hold(goal.trajectory, hold_duration=4.0)
        goal.goal_time_tolerance = Duration(sec=16, nanosec=0)
        for joint_name in self.joint_names:
            goal.goal_tolerance.append(
                JointTolerance(name=joint_name, position=0.06, velocity=0.08, acceleration=0.0)
            )
        self.get_logger().info(
            f"Executing planned {self._phase} trajectory via "
            f"/{self.arm_side}_joint_trajectory_controller/follow_joint_trajectory"
        )
        self._execute_started_at = time.monotonic()
        future = self.trajectory_client.send_goal_async(goal)
        future.add_done_callback(self._on_execute_goal_response)

    def _verify_start_matches_current(self, trajectory) -> bool:
        if not trajectory.points:
            self.get_logger().error(f"{self._phase} trajectory has no points")
            return False
        current = self.wait_for_current(timeout_sec=2.0)
        start = list(trajectory.points[0].positions)
        max_error = max(abs(a - b) for a, b in zip(current, start))
        if max_error > 0.08:
            self.get_logger().error(
                f"Refusing to execute stale {self._phase} trajectory: "
                f"current-to-start max error {math.degrees(max_error):.1f} deg > 4.6 deg. "
                "Replan from the actual current state."
            )
            return False
        return True

    def _append_final_hold(self, trajectory, hold_duration: float) -> None:
        points = trajectory.points
        if not points:
            return
        final = points[-1]
        hold = type(final)()
        hold.positions = list(final.positions)
        hold.velocities = [0.0] * len(final.positions)
        hold.accelerations = []
        hold.effort = []
        _set_duration_from_sec(hold.time_from_start, _duration_to_sec(final.time_from_start) + hold_duration)
        points.append(hold)
        self.get_logger().info(f"Appended {hold_duration:.1f}s final hold point for {self._phase}")

    def _stretch_trajectory_timing(self, trajectory) -> None:
        points = trajectory.joint_trajectory.points
        if not points:
            return
        original_duration = _duration_to_sec(points[-1].time_from_start)
        target_duration = max(float(self.duration_per_segment), original_duration)
        if original_duration <= 1e-6:
            step = target_duration / max(1, len(points))
            for idx, point in enumerate(points, start=1):
                _set_duration_from_sec(point.time_from_start, idx * step)
            self.get_logger().info(
                f"Retimed {self._phase} trajectory from empty timing to {target_duration:.2f}s"
            )
            return
        if target_duration <= original_duration:
            return
        scale = target_duration / original_duration
        for point in points:
            _set_duration_from_sec(point.time_from_start, _duration_to_sec(point.time_from_start) * scale)
            point.velocities = []
            point.accelerations = []
            point.effort = []
        self.get_logger().info(
            f"Retimed {self._phase} trajectory from {original_duration:.2f}s to {target_duration:.2f}s "
            f"(scale={scale:.2f})"
        )

    def _on_execute_goal_response(self, future) -> None:
        goal_handle = future.result()
        if not goal_handle.accepted:
            self.get_logger().error(f"ExecuteTrajectory {self._phase} goal rejected")
            self.success = False
            self.result_received = True
            return
        goal_handle.get_result_async().add_done_callback(self._on_execute_result)

    def _on_execute_result(self, future) -> None:
        result = future.result().result
        ok = result.error_code == result.SUCCESSFUL
        if not ok:
            self.get_logger().error(
                f"FollowJointTrajectory {self._phase} failed: error_code={result.error_code}, "
                f"error_string={result.error_string}"
            )
            self.success = False
            self.result_received = True
            return
        self.get_logger().info(f"FollowJointTrajectory {self._phase} succeeded")
        _, executed_target = self._targets[self._target_index]
        if not self.wait_for_target_reached(executed_target):
            self.get_logger().error(
                f"{self._phase} controller reported success, but the arm did not reach the target. "
                "Aborting before the next segment."
            )
            self.success = False
            self.result_received = True
            return
        if self._target_index + 1 < len(self._targets):
            self._target_index += 1
            next_phase, next_target = self._targets[self._target_index]
            time.sleep(1.0)
            self._send_moveit_goal(next_target, phase=next_phase)
            return
        self.success = True
        self.result_received = True


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Move an arm to startup clearance through a side-lift waypoint.")
    parser.add_argument("--arm-side", choices=["right", "left"], default="right")
    parser.add_argument("--side", choices=["right", "left"], default="right")
    parser.add_argument("--point-name", default="clearance_high")
    parser.add_argument("--teaching-points", type=Path, default=REPO_ROOT / "config" / "teaching_points.yaml")
    parser.add_argument("--execute", action="store_true")
    parser.add_argument("--duration-per-segment", type=float, default=8.0)
    parser.add_argument("--plan-only", action="store_true")
    parser.add_argument("--plan-output", type=Path, help="Save plan-only joint waypoints as JSON")
    parser.add_argument("--strategy", choices=["via_side", "lift_then_ready", "direct"], default="via_side")
    parser.add_argument("--lift-tcp-first", action="store_true")
    parser.add_argument("--lift-target-z", type=float, default=0.43)
    parser.add_argument("--lift-speed", type=float, default=0.12)
    parser.add_argument("--lift-max-step", type=float, default=0.004)
    parser.add_argument("--lift-jump-threshold", type=float, default=2.0)
    parser.add_argument("--lift-min-fraction", type=float, default=0.95)
    parser.add_argument("--frame-id", default="openarm_body_link0")
    parser.add_argument("--target-link", default=None)
    parser.add_argument(
        "--manage-front-table",
        action="store_true",
        help="Temporarily remove front_table during execute-mode ready recovery, then restore it.",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    if args.execute and args.plan_output is not None:
        raise ValueError("--plan-output cannot be combined with --execute")
    ready = load_ready_joints(args.teaching_points, args.point_name)
    outward = None
    if args.arm_side == "right" and args.strategy == "via_side":
        outward = load_ready_joints(args.teaching_points, "right_outward_clearance_high")
    if args.strategy == "lift_then_ready":
        args.lift_tcp_first = True
    rclpy.init()
    node = None
    manage_front_table = False
    table_removed = False
    try:
        node = ReadyViaSide(
            args.arm_side,
            ready,
            ready,
            args.execute,
            args.duration_per_segment,
            plan_only=not args.execute or args.plan_only,
            plan_output=args.plan_output,
        )
        manage_front_table = bool(args.manage_front_table)
        if manage_front_table:
            table_removed = node.apply_front_table(remove=True)
            if not table_removed:
                node.get_logger().error(
                    "Aborting because front_table could not be removed for recovery planning. "
                    "Do not plan/execute with stale or unknown table scene state."
                )
                return 1
        run_lift_tcp_first(args)
        current = node.wait_for_current()
        waypoint_targets = (
            direct_ready_waypoints(current, ready)
            if args.strategy in ("lift_then_ready", "direct")
            else clearance_waypoints(current, ready, args.side, outward=outward)
        )
        node._targets = [
            (f"waypoint_{idx + 1}", target)
            for idx, target in enumerate(waypoint_targets)
        ]
        node.send()
        while rclpy.ok() and not node.result_received:
            rclpy.spin_once(node, timeout_sec=0.1)
            if node._execute_started_at is not None and time.monotonic() - node._execute_started_at > 30.0:
                node.get_logger().error("Timed out waiting for ExecuteTrajectory result.")
                node.success = False
                node.result_received = True
        result_code = 0 if node.success else 1
        return result_code
    finally:
        if node is not None and manage_front_table and table_removed:
            if not node.apply_front_table(remove=False):
                node.get_logger().error("Failed to restore front_table after recovery.")
        if node is not None:
            node.destroy_node()
        rclpy.shutdown()


if __name__ == "__main__":
    sys.exit(main())
