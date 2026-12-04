#!/usr/bin/env python3
from __future__ import annotations

import argparse
import fcntl
import json
import select
import shutil
import sys
import termios
import threading
import time
import tty
import uuid
from pathlib import Path

import numpy as np
import rclpy
import yaml
from rclpy.executors import SingleThreadedExecutor
from rclpy.node import Node
from rclpy.utilities import try_shutdown
from scipy.spatial.transform import Rotation
from sensor_msgs.msg import JointState

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))

from src.controllers.serial_chain_kinematics import SerialChainKinematics  # noqa: E402
from src.teleop.demo_recorder import DemoRecorder, pose6  # noqa: E402
from src.teleop.leader_reader import ArmSnapshot, snapshot_from_joint_state  # noqa: E402
from src.teleop.pose_mapper import PoseMapper  # noqa: E402
from src.teleop.teleop_controller import TeleopController  # noqa: E402
from src.teleop.teleop_safety import SafetyFilter  # noqa: E402
from src.teleop.teleop_state_machine import TeleopState, TeleopStateMachine  # noqa: E402
from src.teleop.right_arm_position import RightArmPositionController  # noqa: E402
from src.teleop.can_link_guard import CanLinkGuard  # noqa: E402


class Keys:
    def __enter__(self):
        self.fd = sys.stdin.fileno()
        self.original = termios.tcgetattr(self.fd)
        tty.setcbreak(self.fd)
        return self

    def __exit__(self, *_args):
        termios.tcsetattr(self.fd, termios.TCSADRAIN, self.original)

    def poll(self) -> str | None:
        readable, _, _ = select.select([sys.stdin], [], [], 0.0)
        return sys.stdin.read(1) if readable else None


class RealSenseLatestFrame:
    def __init__(self, cfg: dict) -> None:
        import pyrealsense2 as rs

        self.rs = rs
        self.pipeline = rs.pipeline()
        camera = rs.config()
        camera.enable_device(str(cfg["serial"]))
        camera.enable_stream(
            rs.stream.color,
            int(cfg["width"]),
            int(cfg["height"]),
            rs.format.bgr8,
            int(cfg["fps"]),
        )
        self.pipeline.start(camera)
        self.lock = threading.Lock()
        self.frame: np.ndarray | None = None
        self.timestamp = 0.0
        self.index = 0
        self.stopping = threading.Event()
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()

    def _run(self) -> None:
        while not self.stopping.is_set():
            try:
                frames = self.pipeline.wait_for_frames(500)
                color = frames.get_color_frame()
                if not color:
                    continue
                frame = np.asanyarray(color.get_data()).copy()
                with self.lock:
                    self.frame = frame
                    self.timestamp = time.monotonic()
                    self.index += 1
            except RuntimeError:
                continue

    def latest(self) -> tuple[np.ndarray, float, int] | None:
        with self.lock:
            if self.frame is None:
                return None
            return self.frame.copy(), self.timestamp, self.index

    def close(self) -> None:
        self.stopping.set()
        self.thread.join(timeout=1.0)
        self.pipeline.stop()


class TeleopNode(Node):
    def __init__(self, cfg: dict) -> None:
        super().__init__("leader_follower_teleop")
        self.cfg = cfg
        self.left_kin = SerialChainKinematics.from_urdf_file(
            cfg["urdf_path"], "left", cfg["base_frame"], "openarm_left_hand_tcp"
        )
        self.right_kin = SerialChainKinematics.from_urdf_file(
            cfg["urdf_path"], "right", cfg["base_frame"], "openarm_right_hand_tcp"
        )
        self.left: ArmSnapshot | None = None
        self.right: ArmSnapshot | None = None
        self.left_gripper: float | None = None
        self.right_gripper: float | None = None
        self.create_subscription(JointState, "/joint_states", self._on_joint_state, 30)

    def _on_joint_state(self, msg: JointState) -> None:
        stamp = time.monotonic()
        self.left = snapshot_from_joint_state(
            msg.name, msg.position, msg.velocity, stamp, "left", self.left_kin
        )
        self.right = snapshot_from_joint_state(
            msg.name, msg.position, msg.velocity, stamp, "right", self.right_kin
        )
        by_name = {name: i for i, name in enumerate(msg.name)}
        li = by_name.get("openarm_left_finger_joint1")
        ri = by_name.get("openarm_right_finger_joint1")
        self.left_gripper = float(msg.position[li]) if li is not None else None
        self.right_gripper = float(msg.position[ri]) if ri is not None else None

    def spin_and_check(self, timeout: float = 0.0) -> None:
        max_age = float(self.cfg["state_timeout_sec"])
        deadline = time.monotonic() + max(0.0, timeout)
        while True:
            now = time.monotonic()
            if self.left is not None and self.right is not None:
                if now - self.left.received_monotonic <= max_age and now - self.right.received_monotonic <= max_age:
                    return
            if now >= deadline:
                if self.left is None or self.right is None:
                    raise RuntimeError("waiting for complete left/right joint state")
                raise RuntimeError("leader/follower joint state is stale")
            time.sleep(min(0.01, deadline - now))


def spatial_action(previous: np.ndarray, current: np.ndarray) -> np.ndarray:
    translation = current[:3, 3] - previous[:3, 3]
    rotation = current[:3, :3] @ previous[:3, :3].T
    return np.concatenate([translation, Rotation.from_matrix(rotation).as_rotvec()])


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="OpenArm left-leader/right-follower teleop (dry-run first).")
    parser.add_argument("--config", type=Path, default=REPO_ROOT / "config" / "teleop_leader_follower.yaml")
    parser.add_argument("--dry-run", action="store_true", help="Read/compute only; never creates a robot command publisher")
    parser.add_argument("--execute", action="store_true", help="Allow right-arm commands; S then Space are still required to move")
    parser.add_argument("--translation-only", action="store_true", help="Lock follower orientation at episode reference")
    parser.add_argument("--record", action="store_true", help="Record synchronized right-camera/state/command episodes")
    parser.add_argument("--target-cell", type=int, nargs=3, default=None)
    parser.add_argument("--attachment-direction", default=None)
    parser.add_argument("--context-size", type=int, default=None)
    parser.add_argument("--urdf", type=Path, default=Path("/home/yjd/openarm_ws/generated/v10_bimanual.urdf"))
    parser.add_argument("--base-frame", default="openarm_body_link0")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    lock_path = REPO_ROOT / "logs" / "leader_follower_teleop.lock"
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    session_lock = lock_path.open("a")
    try:
        fcntl.flock(session_lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        raise SystemExit("A leader-follower session is already running; close it before starting another")
    payload = yaml.safe_load(args.config.read_text(encoding="utf-8"))
    cfg = payload["teleop"]
    if args.dry_run and args.execute:
        raise SystemExit("Choose either --dry-run or --execute")
    execute = bool(args.execute)
    if execute and not sys.stdin.isatty():
        raise SystemExit("Real execution requires an interactive terminal for pause and stop controls")
    if not args.urdf.is_file():
        raise SystemExit(f"URDF not found: {args.urdf}")
    cfg = dict(cfg, urdf_path=str(args.urdf), base_frame=args.base_frame)
    can_guard = CanLinkGuard(cfg['can_interfaces']) if execute else None
    if can_guard is not None:
        can_guard.check()

    scales = {
        "normal": float(cfg["translation_scale_normal"]),
        "fine": float(cfg["translation_scale_fine"]),
    }
    rotation_scales = {
        "normal": float(cfg["rotation_scale_normal"]),
        "fine": float(cfg["rotation_scale_fine"]),
    }
    orientation_cfg = cfg.get("orientation_mapping", {})
    orientation_enabled = bool(cfg.get("orientation_enabled", False)) and not bool(args.translation_only)
    mapper = PoseMapper(
        np.asarray(cfg["mapping_matrix"], dtype=np.float64),
        scales,
        float(cfg["translation_deadband_m"]),
        rotation_scales=rotation_scales,
        rotation_deadband_rad=np.deg2rad(float(cfg["rotation_deadband_deg"])),
        orientation_enabled=orientation_enabled,
        orientation_axis_signs=tuple(
            float(v) for v in orientation_cfg.get("axis_signs", [1.0, 1.0, 1.0])
        ),
        orientation_axes=tuple(
            bool(v) for v in orientation_cfg.get("enabled_axes", [True, True, True])
        ),
    )
    safety = SafetyFilter(
        np.asarray(cfg["workspace_bounds"]["min"], dtype=np.float64),
        np.asarray(cfg["workspace_bounds"]["max"], dtype=np.float64),
        float(cfg["max_translation_step_m"]),
        orientation_enabled=orientation_enabled,
        max_rotation_step_rad=np.deg2rad(float(cfg["max_rotation_step_deg"])),
    )
    controller = TeleopController(mapper, safety, float(cfg.get("target_smoothing_alpha", 1.0)))
    machine = TeleopStateMachine()
    recorder = DemoRecorder(Path(cfg["record_output_dir"]))
    camera = None
    if args.record:
        camera = RealSenseLatestFrame(cfg["right_wrist_camera"])

    goal = {
        "target_cell": args.target_cell or cfg["goal"]["target_cell"],
        "attachment_direction": args.attachment_direction or cfg["goal"]["attachment_direction"],
        "target_context_size": args.context_size or cfg["goal"]["target_context_size"],
        "task": cfg["task"],
    }
    rclpy.init()
    node = TeleopNode(cfg)
    executor = SingleThreadedExecutor()
    executor.add_node(node)
    executor_thread = threading.Thread(target=executor.spin, daemon=True)
    executor_thread.start()
    servo = RightArmPositionController(node, cfg, node.right_kin) if execute else None
    last_status = 0.0
    last_record = 0.0
    record_period = 1.0 / float(cfg["record_rate_hz"])
    previous_labeled_command: np.ndarray | None = None
    last_pause_reason = "none"
    servo_debug = "servo_err_mm=0.0 qdot_max=0.0"
    tracking_error_cycles = 0
    tracking_error_stall_cycles = 0
    previous_actual_error = float("inf")
    sample_index = 0
    episode_image_dir: Path | None = None
    trace_path = REPO_ROOT / 'logs' / ('teleop_feedback_' + time.strftime('%Y%m%d_%H%M%S') + '.jsonl')
    trace = trace_path.open('a', buffering=1)
    try:
        node.spin_and_check(timeout=3.0)
        period = 1.0 / float(cfg["control_rate_hz"])
        if execute:
            print("REAL EXECUTION ARMED: right arm is stationary until S then SPACE", flush=True)
            print(f"BACKEND: {cfg['teleop_controller']}; pause restores positioning JTC", flush=True)
        else:
            print("DRY RUN: no right-arm command publisher is created", flush=True)
        print("S start | SPACE freeze/resume | R recenter | F fine | O rotation-only | E success | X failure | Q stop", flush=True)
        print(f"FEEDBACK LOG: {trace_path}", flush=True)
        with Keys() as keys:
            while rclpy.ok() and machine.state != TeleopState.STOPPED:
                tick = time.monotonic()
                try:
                    key = keys.poll()
                    if key in ("q", "Q", "\x1b"):
                        if servo is not None and servo.active:
                            servo.disable(node.right.joint_positions)
                        if recorder.episode_id is not None:
                            recorder.discard_pending()
                            recorder.finish("aborted", time.monotonic())
                        machine.stop()
                        break
                    if can_guard is not None:
                        can_guard.check()
                    node.spin_and_check()
                    leader = node.left.tcp_pose
                    actual = node.right.tcp_pose
                    if key in ("s", "S") and machine.state == TeleopState.IDLE:
                        episode_id = time.strftime("%Y%m%d_%H%M%S") + "_" + uuid.uuid4().hex[:6]
                        controller.begin(leader, actual)
                        machine.start_episode(episode_id)
                        if args.record:
                            recorder.begin(episode_id, {"task": goal, "mode": "execute" if execute else "dry_run", "action_source": "right_sent_joint_command_fk" if execute else "dry_run_geometry_target"})
                            episode_image_dir = Path(cfg["record_output_dir"]) / episode_id / "images"
                            episode_image_dir.mkdir(parents=True, exist_ok=True)
                        previous_labeled_command = None
                        print(
                            "ARMED episode="
                            f"{episode_id}; right orientation "
                            f"{'mapped' if orientation_enabled else 'fixed'}",
                            flush=True,
                        )
                    elif key == " " and machine.state in {TeleopState.ARMED, TeleopState.TELEOP, TeleopState.PAUSED}:
                        was_active = machine.state == TeleopState.TELEOP
                        machine.toggle_teleop()
                        if servo is not None:
                            if machine.state == TeleopState.TELEOP:
                                last_pause_reason = "none"
                                tracking_error_cycles = 0
                                tracking_error_stall_cycles = 0
                                previous_actual_error = float("inf")
                                controller.resume_at_actual(node.left.tcp_pose, node.right.tcp_pose)
                                servo.enable(node.right.joint_positions, controller.freeze())
                                node.spin_and_check()
                                leader, actual = node.left.tcp_pose, node.right.tcp_pose
                                controller.resume_at_actual(leader, actual)
                            elif was_active:
                                servo.disable(node.right.joint_positions)
                        recorder.discard_pending()
                        previous_labeled_command = None
                        recorder.add_event("teleop_state", time.monotonic(), state=machine.state.value)
                        print(f"state={machine.state.value}", flush=True)
                    elif key in ("r", "R") and machine.state == TeleopState.TELEOP:
                        if servo is not None and servo.active:
                            servo.disable(node.right.joint_positions)
                        machine.begin_clutch()
                        recorder.discard_pending()
                        previous_labeled_command = None
                        recorder.add_event("clutch_begin", time.monotonic())
                        print("CLUTCH: right target frozen; move left leader freely, press r to recenter", flush=True)
                    elif key in ("r", "R") and machine.clutch_active:
                        controller.recenter(leader)
                        machine.finish_clutch()
                        if servo is not None:
                            controller.resume_at_actual(node.left.tcp_pose, node.right.tcp_pose)
                            servo.enable(node.right.joint_positions, controller.freeze())
                            node.spin_and_check()
                            leader, actual = node.left.tcp_pose, node.right.tcp_pose
                            controller.resume_at_actual(leader, actual)
                        recorder.add_event("clutch_recenter", time.monotonic(), right_command_tcp=pose6(controller.freeze()))
                        previous_labeled_command = None
                        print("CLUTCH RELEASED: mapping origin recentered at held pose", flush=True)
                    elif key in ("f", "F") and machine.state in {TeleopState.ARMED, TeleopState.TELEOP, TeleopState.PAUSED}:
                        mode = machine.change_mode()
                        if controller.right_target_pose is not None:
                            controller.set_mode(mode, leader)
                        recorder.discard_pending()
                        previous_labeled_command = None
                        recorder.add_event("mode_change", time.monotonic(), mode=mode)
                        print(f"mode={mode}; command target continuous", flush=True)
                    elif key in ("o", "O") and machine.state in {TeleopState.ARMED, TeleopState.TELEOP, TeleopState.PAUSED}:
                        orientation_only = controller.toggle_orientation_only(leader)
                        recorder.discard_pending()
                        previous_labeled_command = None
                        recorder.add_event("motion_mode_change", time.monotonic(), orientation_only=orientation_only)
                        print(f"motion={'ROTATION ONLY' if orientation_only else 'POSITION + ROTATION'}; origin recentered", flush=True)
                    elif key in ("e", "E", "x", "X") and machine.state not in {TeleopState.IDLE, TeleopState.STOPPED}:
                        if servo is not None and servo.active:
                            servo.disable(node.right.joint_positions)
                        outcome = "failure" if key in ("x", "X") else "success"
                        recorder.discard_pending()
                        if args.record:
                            print(f"episode saved: {recorder.finish(outcome, time.monotonic())}", flush=True)
                        machine.end_episode(outcome)
                        controller.end(actual)
                        previous_labeled_command = None
                        print(f"episode ended ({outcome}); state=IDLE", flush=True)

                    if machine.state == TeleopState.TELEOP:
                        previous = controller.right_target_pose.copy()
                        safety_result = controller.update(leader)
                        if not safety_result.accepted:
                            machine._event("target_blocked", reason=safety_result.blocked_reason)
                            recorder.add_event("target_blocked", time.monotonic(), reason=safety_result.blocked_reason)
                            if servo is not None and servo.active:
                                servo.disable(node.right.joint_positions)
                            machine.toggle_teleop()
                            recorder.discard_pending()
                            previous_labeled_command = None
                            last_pause_reason = f"safety:{safety_result.blocked_reason}"
                            print(f"AUTO-PAUSED: safety block ({safety_result.blocked_reason})", flush=True)
                        current_command = controller.freeze()
                        if servo is not None and safety_result.accepted:
                            servo_error, max_joint_speed = servo.publish(
                                node.right.joint_positions, current_command
                            )
                            servo_debug = (
                                f"servo_err_mm={servo_error * 1000:.1f} "
                                f"qdot_max={max_joint_speed:.3f}"
                            )
                            # Executor checks actual-to-sent-command lag and stall.
                            # A changing leader goal is not evidence of a stalled arm.
                        if args.record and machine.state == TeleopState.TELEOP and safety_result.accepted:
                            now = time.monotonic()
                            if now - last_record >= record_period:
                                frame_info = camera.latest()
                                if frame_info is None:
                                    raise RuntimeError("right-wrist camera has no frame; stopping episode capture")
                                frame, image_stamp, frame_id = frame_info
                                import cv2

                                image_path = episode_image_dir / f"frame_{sample_index:06d}.jpg"
                                cv2.imwrite(str(image_path), frame)
                                sent_command = servo.command_pose() if servo is not None else current_command
                                if previous_labeled_command is not None:
                                    recorder.label_pending(spatial_action(previous_labeled_command, sent_command))
                                recorder.capture_observation(
                                    timestamp=now,
                                    wrist_image_timestamp_monotonic=image_stamp,
                                    wrist_image_frame_id=frame_id,
                                    wrist_image_path=str(image_path),
                                    leader_tcp_debug=pose6(leader),
                                    right_actual_tcp=pose6(actual),
                                    right_command_tcp=pose6(sent_command),
                                    geometry_goal_tcp=pose6(current_command),
                                    right_joint_positions=node.right.joint_positions.tolist(),
                                    right_joint_velocities=None if node.right.joint_velocities is None else node.right.joint_velocities.tolist(),
                                    right_gripper_state=node.right_gripper,
                                    teleop_mode=machine.mode,
                                    orientation_only=controller.orientation_only,
                                    clutch_state=machine.clutch_active,
                                    goal=goal,
                                    status=machine.state.value,
                                )
                                previous_labeled_command = sent_command.copy()
                                last_record = now
                                sample_index += 1

                    if machine.state in {TeleopState.ARMED, TeleopState.PAUSED} and controller.right_target_pose is not None:
                        current_command = controller.freeze()
                    else:
                        current_command = controller.right_target_pose
                    if current_command is not None and time.monotonic() - last_status > 0.5:
                        left_rel = np.zeros(3) if not mapper.initialized else (leader[:3, 3] - mapper.leader_reference[:3, 3]) * 1000
                        right_rel = (current_command[:3, 3] - mapper.follower_reference[:3, 3]) * 1000 if mapper.initialized else np.zeros(3)
                        actual_rel = (actual[:3, 3] - current_command[:3, 3]) * 1000
                        status = (
                            f"{machine.state.value} {machine.mode} "
                            f"{'ROT' if controller.orientation_only else '6D'} "
                            f"exec={'ON' if servo is not None and servo.active else 'OFF'} "
                            f"err={np.linalg.norm(actual_rel):.1f}mm "
                        )
                        if servo is not None and servo.active and servo.policy.limiting_joints:
                            status += 'LIMIT=' + ','.join(f'J{i}' for i in servo.policy.limiting_joints) + ' '
                        if servo is not None and servo.active and (servo.waiting_for_feedback or servo.speed_scale < .99):
                            status += f"CATCHUP={servo.speed_scale:.0%} "
                        status += f"Lmm={np.round(left_rel,1).tolist()}"
                        if last_pause_reason != 'none':
                            status += f" reason={last_pause_reason}"
                        width = max(20, shutil.get_terminal_size().columns - 1)
                        print('\r' + status[:width].ljust(width), end='', flush=True)
                        trace.write(json.dumps({
                            'timestamp_monotonic': time.monotonic(), 'state': machine.state.value,
                            'pause_reason': last_pause_reason,
                            'geometry_goal_tcp': pose6(current_command), 'right_actual_tcp': pose6(actual),
                            'right_actual_joints': node.right.joint_positions.tolist(),
                            'right_sent_joints': servo.commanded_joints.tolist() if servo is not None and servo.commanded_joints is not None else None,
                            'right_sent_tcp': pose6(servo.command_pose()) if servo is not None and servo.commanded_joints is not None else None,
                            'speed_scale': servo.speed_scale if servo is not None else None,
                            'orientation_only': controller.orientation_only,
                        }) + '\n')
                        last_status = time.monotonic()
                except Exception as exc:
                    recorder.discard_pending()
                    changed_reason = last_pause_reason != str(exc)
                    last_pause_reason = str(exc)
                    if changed_reason:
                        print(f"\nPAUSED: {exc}", flush=True)
                    if servo is not None and servo.active:
                        servo.disable(node.right.joint_positions)
                    if machine.state == TeleopState.TELEOP:
                        machine.toggle_teleop()
                remaining = period - (time.monotonic() - tick)
                if remaining > 0.0:
                    time.sleep(remaining)
    finally:
        trace.close()
        if recorder.episode_id is not None:
            recorder.discard_pending()
            recorder.finish("aborted", time.monotonic())
        if servo is not None and servo.active and node.right is not None:
            servo.disable(node.right.joint_positions)
        if camera is not None:
            camera.close()
        executor.shutdown()
        executor_thread.join(timeout=1.0)
        node.destroy_node()
        try_shutdown()
        print("", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
