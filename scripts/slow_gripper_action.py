#!/usr/bin/env python3
from __future__ import annotations

import argparse
import math
import sys
import time
from dataclasses import dataclass

import rclpy
from control_msgs.action import GripperCommand
from rclpy.action import ActionClient
from rclpy.node import Node
from sensor_msgs.msg import JointState


@dataclass
class GripperStepResult:
    ok: bool
    position: float | None = None
    effort: float | None = None
    stalled: bool = False
    reached_goal: bool = False


class SlowGripperAction(Node):
    def __init__(
        self,
        arm_side: str,
        target_position: float,
        max_effort: float,
        duration: float,
        steps: int,
        settle_time: float,
        stop_on_stall: bool,
        position_epsilon: float,
        stagnant_steps: int,
    ) -> None:
        super().__init__("slow_gripper_action")
        self.arm_side = arm_side
        self.target_position = target_position
        self.max_effort = max_effort
        self.duration = duration
        self.steps = max(1, steps)
        self.settle_time = settle_time
        self.stop_on_stall = stop_on_stall
        self.position_epsilon = max(0.0, float(position_epsilon))
        self.stagnant_steps = max(1, int(stagnant_steps))
        self.joint_name = f"openarm_{arm_side}_finger_joint1"
        self.current_position: float | None = None
        self.current_received_at = None
        self.last_outcome = None
        self.create_subscription(JointState, "/joint_states", self.on_joint_state, 10)
        self.client = ActionClient(self, GripperCommand, f"/{arm_side}_gripper_controller/gripper_cmd")

    def on_joint_state(self, msg: JointState) -> None:
        if self.joint_name not in msg.name:
            return
        value = float(msg.position[msg.name.index(self.joint_name)])
        if math.isfinite(value):
            self.current_position = value
            self.current_received_at = time.monotonic()

    def wait_for_current_position(self, timeout_sec: float = 3.0) -> float:
        deadline = time.monotonic() + timeout_sec
        while rclpy.ok() and time.monotonic() < deadline:
            rclpy.spin_once(self, timeout_sec=0.1)
            if (self.current_position is not None and self.current_received_at is not None
                    and time.monotonic() - self.current_received_at <= 0.5):
                return self.current_position
        raise RuntimeError(f"Timed out waiting for /joint_states joint {self.joint_name}")

    def send_goal(self, position: float) -> GripperStepResult:
        goal = GripperCommand.Goal()
        goal.command.position = float(position)
        goal.command.max_effort = float(self.max_effort)
        future = self.client.send_goal_async(goal)
        rclpy.spin_until_future_complete(self, future, timeout_sec=2.0)
        if not future.done() or future.result() is None:
            self.get_logger().error("Timed out sending gripper goal")
            return GripperStepResult(ok=False)
        goal_handle = future.result()
        if not goal_handle.accepted:
            self.get_logger().error("Gripper goal rejected")
            return GripperStepResult(ok=False)
        result_future = goal_handle.get_result_async()
        rclpy.spin_until_future_complete(self, result_future, timeout_sec=2.0)
        if not result_future.done() or result_future.result() is None:
            self.get_logger().error("Gripper result timed out; canceling, not continuing the step sequence")
            cancel = goal_handle.cancel_goal_async()
            rclpy.spin_until_future_complete(self, cancel, timeout_sec=2.0)
            return GripperStepResult(ok=False)
        result = result_future.result().result
        self.get_logger().info(
            f"step result: position={result.position:.4f}, effort={result.effort:.3f}, "
            f"stalled={result.stalled}, reached_goal={result.reached_goal}"
        )
        return GripperStepResult(
            ok=True,
            position=float(result.position),
            effort=float(result.effort),
            stalled=bool(result.stalled),
            reached_goal=bool(result.reached_goal),
        )

    def hold_measured_after_stop(self, reason: str) -> bool:
        """Unload accumulated position error; this is NOT regulated grip force.

        Equal measured/target position can reduce grip force and allow slipping.
        A new lift must independently recheck grasp evidence. No repeated squeeze.
        """
        try:
            current = self.wait_for_current_position(timeout_sec=1.0)
        except RuntimeError as error:
            self.get_logger().error(f"Cannot replace stopped goal: {error}")
            return False
        if not math.isfinite(current) or not 0.0 <= current <= 0.044:
            self.get_logger().error("Measured finger position outside known joint range")
            return False
        self.get_logger().warn(
            f"{reason}: replacing retained target with measured position {current:.6f} m; "
            "no grip-force regulation or grasp-success claim")
        result = self.send_goal(current)
        return bool(result.ok and not result.stalled and result.reached_goal)

    def run(self) -> bool:
        if not math.isfinite(self.target_position) or not 0 <= self.target_position <= 0.044:
            raise ValueError("Target position must be in the model range 0..0.044 m")
        if not self.client.wait_for_server(timeout_sec=5.0):
            raise RuntimeError(f"Cannot connect to /{self.arm_side}_gripper_controller/gripper_cmd")
        start = self.wait_for_current_position()
        motion = "close" if self.target_position < start else "open"
        self.get_logger().info(
            f"Slow {motion} from {start:.4f} to {self.target_position:.4f}, "
            f"requested_max_effort={self.max_effort} (not a hardware force limit), duration={self.duration:.2f}s, steps={self.steps}, "
            f"stop_on_stall={self.stop_on_stall}"
        )
        closing = self.target_position < start
        last_position = start
        stagnant_count = 0
        sleep_dt = max(0.0, self.duration / self.steps)
        for idx in range(1, self.steps + 1):
            position = start + (self.target_position - start) * idx / self.steps
            self.get_logger().info(f"step {idx}/{self.steps}: target_position={position:.4f}")
            result = self.send_goal(position)
            if not result.ok:
                held = self.hold_measured_after_stop("action_failed_or_timed_out")
                self.last_outcome = {"state": "execution_unconfirmed",
                                     "retained_target_replaced": held, "grasp_confirmed": False}
                return False
            if result.position is not None:
                moved = abs(result.position - last_position)
                if moved <= self.position_epsilon:
                    stagnant_count += 1
                else:
                    stagnant_count = 0
                last_position = result.position
            if result.stalled or (closing and self.stop_on_stall
                                  and stagnant_count >= self.stagnant_steps):
                reason = "reported_stall" if result.stalled else "stagnant_feedback"
                held = self.hold_measured_after_stop(reason)
                self.last_outcome = {
                    "state": "contact_candidate" if closing and held else "blocked_or_unconfirmed",
                    "reason": reason, "retained_target_replaced": held,
                    "grasp_confirmed": False, "force_limited": False,
                }
                # A stalled opening is a failure; never keep opening in later steps.
                return bool(closing and held)
            time.sleep(sleep_dt + self.settle_time)
        if closing:
            held = self.hold_measured_after_stop("close_sequence_finished")
            self.last_outcome = {"state": "contact_or_empty_close_unconfirmed",
                                 "retained_target_replaced": held,
                                 "grasp_confirmed": False, "force_limited": False}
            return held
        self.last_outcome = {"state": "opening_sequence_finished", "grasp_confirmed": False}
        return True


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Step one gripper; replace blocked goals with fresh measured-position hold. max_effort is not enforced by the current position-only hardware.")
    parser.add_argument("--arm-side", choices=["left", "right"], default="right")
    parser.add_argument("--target-position", type=float, default=0.012)
    parser.add_argument("--max-effort", type=float, default=3.0)
    parser.add_argument("--duration", type=float, default=3.0)
    parser.add_argument("--steps", type=int, default=20)
    parser.add_argument("--settle-time", type=float, default=0.03)
    parser.add_argument("--stop-on-stall", action=argparse.BooleanOptionalAction, default=True)
    parser.add_argument("--position-epsilon", type=float, default=0.0005)
    parser.add_argument("--stagnant-steps", type=int, default=3)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    rclpy.init()
    node = SlowGripperAction(
        arm_side=args.arm_side,
        target_position=args.target_position,
        max_effort=args.max_effort,
        duration=args.duration,
        steps=args.steps,
        settle_time=args.settle_time,
        stop_on_stall=args.stop_on_stall,
        position_epsilon=args.position_epsilon,
        stagnant_steps=args.stagnant_steps,
    )
    try:
        ok = node.run()
        if node.last_outcome is not None:
            import json
            print(json.dumps(node.last_outcome), flush=True)
        return 0 if ok else 1
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == "__main__":
    raise SystemExit(main())
