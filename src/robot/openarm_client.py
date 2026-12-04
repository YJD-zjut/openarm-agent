from __future__ import annotations

import json
import shlex
import subprocess
from dataclasses import dataclass
from pathlib import Path

import yaml

from robot.base_robot import BaseRobot


@dataclass
class PoseSpec:
    x: float
    y: float
    z: float


class OpenArmClient(BaseRobot):
    """Thin adapter around existing openarm_ws scripts.

    This intentionally does not introduce a new control stack. It builds on the
    already validated ROS-side scripts in `openarm_ws` and can run in:

    - dry-run mode: only log commands
    - execute mode: actually call the scripts
    """

    def __init__(self, config: dict, logger):
        self.config = config
        self.logger = logger
        self.connected = False
        self.openarm_ws = Path(config["openarm_ws"])
        self.arm_side = config.get("arm_side", "right")
        self.execute_commands = bool(config.get("execute_commands", False))
        self.arm_motion_mode = config.get("arm_motion_mode", "moveit_script")
        self.scene = config.get("scene", {})
        self.orientation = config.get("default_orientation", {})
        self.gripper_action_names = config.get("gripper_action_names", {})
        self.object_catalog = config.get("object_catalog", {})
        self.target_catalog = config.get("target_catalog", {})
        self.ros_python = config.get("ros_python", "/usr/bin/python3")
        self.teaching_points_file = Path(
            config.get(
                "teaching_points_file",
                "/home/yjd/openarm_skill_graph_demo/config/teaching_points.yaml",
            )
        )
        self.teaching_points = {}
        self.safety = config.get("safety", {})
        self.safe_motion = config.get("safe_motion", {})

    def connect(self) -> None:
        activate = self.openarm_ws / "scripts" / "activate_openarm_ws.sh"
        move_script = self.openarm_ws / "src" / "openarm_teleop" / "script" / "move_to_pose.py"
        joint_script = self.openarm_ws / "src" / "openarm_teleop" / "script" / "send_joint_target.py"
        ik_script = self._repo_root() / "scripts" / "ik_joint_target.py"
        moveit_ready_script = self._repo_root() / "scripts" / "moveit_ready_via_side.py"
        required = [activate]
        if self.arm_motion_mode == "moveit_script":
            required.append(move_script)
            if self.config.get("moveit_ready_via_side", False):
                required.append(moveit_ready_script)
        elif self.arm_motion_mode == "teaching_points":
            required.append(joint_script)
        elif self.arm_motion_mode == "ik_joint_target":
            required.append(ik_script)
        missing = [str(path) for path in required if not path.exists()]
        if missing:
            raise FileNotFoundError(f"Missing OpenArm control assets: {missing}")
        self._load_teaching_points()
        self.connected = True
        self.logger.info(
            "OpenArmClient ready: arm_side=%s execute_commands=%s arm_motion_mode=%s",
            self.arm_side,
            self.execute_commands,
            self.arm_motion_mode,
        )

    def disconnect(self) -> None:
        self.connected = False

    def go_to_ready(self) -> None:
        ready_name = self.safety.get("ready_pose_name", "clearance_high")
        if not self._has_teaching_point(ready_name):
            raise KeyError(f"Startup clearance point {ready_name} not found in teaching points")
        self._move_to_teaching_point(ready_name, note=f"move to teaching {ready_name} startup clearance point")

    def go_to_observe(self) -> None:
        if self.config.get("observe_is_startup_pose", False):
            self.logger.info(
                "observe is configured as startup/natural pose; not commanding arm motion"
            )
            return
        observe_name = self.config.get("observe_pose_name", "observe")
        if not self._has_teaching_point(observe_name):
            raise KeyError(f"Observe point {observe_name} not found in teaching points")
        self._move_to_teaching_point(observe_name, note=f"move to teaching {observe_name} point")

    def move_to_pose_xyz(self, x: float, y: float, z: float, note: str) -> None:
        self._move_to_pose(PoseSpec(float(x), float(y), float(z)), note=note)

    def open_gripper(self, note: str = "open gripper") -> None:
        self._set_gripper(self.config["gripper_open"], note=note)

    def close_gripper(self, note: str = "close gripper") -> None:
        self._set_gripper(self.config["gripper_closed"], note=note)

    def preflight_check(self, dry_run: bool = False):
        if not self.execute_commands:
            ready_name = self.safety.get("ready_pose_name", "clearance_high")
            self.logger.info("Dry-run: skipping startup clearance check for %s", ready_name)
            return True, None, None
        if not self.safety.get("require_ready_pose", False):
            return True, None, None

        ready_pose_name = self.safety.get("ready_pose_name", "clearance_high")
        ready_joints = self._load_ready_joints(ready_pose_name)
        current_joints = self._read_current_joint_state()
        joint_errors = [abs(current - ready) for current, ready in zip(current_joints, ready_joints)]
        max_joint_error = max(joint_errors)

        self.logger.info(
            "Startup clearance joint check | current=%s target=%s max_joint_err=%.4f",
            [round(v, 4) for v in current_joints],
            [round(v, 4) for v in ready_joints],
            max_joint_error,
        )

        if max_joint_error <= self.safety.get("ready_joint_tolerance", 0.12):
            return True, {"startup_pose_name": ready_pose_name, "startup_joint_target_rad": ready_joints}, None

        message = (
            f"Current pose is not near startup clearance pose '{ready_pose_name}'.\n"
            "Move the arm to clearance_high before executing the assembly pipeline."
        )
        print(message)
        return False, {
            "startup_pose_name": ready_pose_name,
            "startup_joint_target_rad": ready_joints,
            "current_joint_state_rad": current_joints,
        }, message

    def execute_skill(self, skill_name: str, ctx) -> None:
        if not self.connected:
            raise RuntimeError("OpenArmClient is not connected")

        if skill_name == "detect_object":
            self._detect_object(ctx)
            return
        if skill_name == "move_to_object":
            self._move_to_object(ctx)
            return
        if skill_name == "grasp_object":
            self._grasp_object(ctx)
            return
        if skill_name == "lift_object":
            self._lift_object(ctx)
            return
        if skill_name == "move_to_target":
            self._move_to_target(ctx)
            return
        if skill_name == "place_object":
            self._place_object(ctx)
            return
        if skill_name == "verify_success":
            self.logger.info("Real verify step is still heuristic; marking success for phase-1 scaffold.")
            return
        raise ValueError(f"Unsupported real skill: {skill_name}")

    def _detect_object(self, ctx) -> None:
        scene_objects = self.scene.get("objects", {})
        scene_targets = self.scene.get("targets", {})

        object_spec = self.object_catalog.get(ctx.object_name)
        if object_spec and "pose" in object_spec:
            ctx.object_pose = PoseSpec(**object_spec["pose"])
        elif ctx.object_name in scene_objects:
            ctx.object_pose = PoseSpec(**scene_objects[ctx.object_name])
        else:
            raise KeyError(f"No manual pose configured for object {ctx.object_name}")

        if ctx.target_name is None:
            ctx.target_pose = None
        else:
            target_spec = self.target_catalog.get(ctx.target_name)
            if target_spec and "pose" in target_spec:
                ctx.target_pose = PoseSpec(**target_spec["pose"])
            elif ctx.target_name in scene_targets:
                ctx.target_pose = PoseSpec(**scene_targets[ctx.target_name])
            else:
                raise KeyError(f"No manual pose configured for target {ctx.target_name}")
        self.logger.info(
            "Loaded manual scene poses: object=%s target=%s",
            ctx.object_pose,
            ctx.target_pose,
        )

    def _move_to_object(self, ctx) -> None:
        if self._has_teaching_point("approach"):
            self._move_to_teaching_point("approach", note="move to teaching approach point")
            return
        pose = PoseSpec(ctx.object_pose.x, ctx.object_pose.y, self.config.get("approach_z", 0.18))
        self._move_to_pose(pose, note="hover above object")

    def _grasp_object(self, ctx) -> None:
        if self._has_teaching_point("grasp"):
            if self._has_teaching_point("approach"):
                self._move_to_teaching_point("approach", note="move to teaching approach point")
            self._move_to_teaching_point("grasp", note="move to teaching grasp point")
            self._set_gripper(self.config["gripper_closed"], note="close gripper")
            return
        approach_pose = PoseSpec(ctx.object_pose.x, ctx.object_pose.y, self.config.get("approach_z", 0.18))
        grasp_pose = PoseSpec(ctx.object_pose.x, ctx.object_pose.y, self.config.get("grasp_z", 0.11))
        self._move_to_pose(approach_pose, note="approach grasp pose")
        self._move_to_pose(grasp_pose, note="descend to grasp pose")
        self._set_gripper(self.config["gripper_closed"], note="close gripper")

    def _lift_object(self, ctx) -> None:
        if self._has_teaching_point("lift"):
            self._move_to_teaching_point("lift", note="move to teaching lift point")
            return
        pose = PoseSpec(ctx.object_pose.x, ctx.object_pose.y, self.config.get("lift_z", 0.22))
        self._move_to_pose(pose, note="lift object")

    def _move_to_target(self, ctx) -> None:
        clearance = self.scene.get("place_clearance_z", 0.10)
        pose = PoseSpec(ctx.target_pose.x, ctx.target_pose.y, ctx.target_pose.z + clearance)
        self._move_to_pose(pose, note="move above target")

    def _place_object(self, ctx) -> None:
        if self.scene.get("place_at_clearance_height", False):
            place_z = ctx.target_pose.z + self.scene.get("place_clearance_z", 0.10)
        else:
            place_z = ctx.target_pose.z
        pose = PoseSpec(ctx.target_pose.x, ctx.target_pose.y, place_z)
        self._move_to_pose(pose, note="place pose")
        self._set_gripper(self.config["gripper_open"], note="open gripper")

    def _move_to_pose(self, pose: PoseSpec, note: str) -> None:
        self._validate_pose(pose)
        roll = self.orientation.get("roll", 0.0)
        pitch = self.orientation.get("pitch", 0.0)
        yaw = self.orientation.get("yaw", 0.0)
        if self.arm_motion_mode == "moveit_script":
            move_script = self._repo_root() / "scripts" / "safe_move_to_pose.py"
            cmd = [
                self.ros_python,
                str(move_script),
                self.arm_side,
                str(pose.x),
                str(pose.y),
                str(pose.z),
                "--roll",
                str(roll),
                "--pitch",
                str(pitch),
                "--yaw",
                str(yaw),
                "--frame-id",
                str(self.config.get("moveit_pose_frame", "openarm_body_link0")),
                "--orientation-mode",
                str(self.config.get("moveit_orientation_mode", "preserve-current")),
                "--target-link",
                str(self.config.get("moveit_target_link", f"openarm_{self.arm_side}_hand_tcp")),
                "--position-tolerance",
                str(self.config.get("moveit_position_tolerance", 0.015)),
                "--orientation-tolerance",
                str(self.config.get("moveit_orientation_tolerance", 0.08)),
                "--yaw-tolerance",
                str(self.config.get("moveit_yaw_tolerance", 0.20)),
                "--orientation-weight",
                str(self.config.get("moveit_orientation_weight", 1.0)),
            ]
        elif self.arm_motion_mode == "ik_joint_target":
            ik_script = self._repo_root() / "scripts" / "ik_joint_target.py"
            cmd = [
                self.ros_python,
                str(ik_script),
                "--arm-side",
                self.arm_side,
                "--x",
                str(pose.x),
                "--y",
                str(pose.y),
                "--z",
                str(pose.z),
                "--roll",
                str(roll),
                "--pitch",
                str(pitch),
                "--yaw",
                str(yaw),
                "--orientation-mode",
                str(self.config.get("ik_orientation_mode", "fixed")),
                "--publish-hz",
                str(self.config.get("teaching_joint_publish_hz", 50.0)),
                "--move-duration",
                str(self.config.get("teaching_joint_move_duration", 3.0)),
                "--settle-time",
                str(self.config.get("teaching_joint_settle_time", 1.0)),
            ]
        else:
            raise NotImplementedError(f"Unsupported arm_motion_mode: {self.arm_motion_mode}")
        self._run_ros_command(cmd, note, wrap_safe_motion=True)

    def _move_to_teaching_point(self, point_name: str, note: str) -> None:
        point = self.teaching_points[point_name]
        if self.arm_motion_mode == "moveit_script" and self.config.get("moveit_ready_via_side", False):
            moveit_ready_script = self._repo_root() / "scripts" / "moveit_ready_via_side.py"
            cmd = [
                self.ros_python,
                str(moveit_ready_script),
                "--arm-side",
                self.arm_side,
                "--side",
                str(self.config.get("moveit_ready_side", "right")),
                "--point-name",
                point_name,
                "--teaching-points",
                str(self.teaching_points_file),
                "--execute",
                "--strategy",
                str(self.config.get("moveit_ready_strategy", "via_side")),
                "--lift-target-z",
                str(self.config.get("moveit_ready_lift_target_z", 0.43)),
            ]
            if self.config.get("moveit_ready_manage_front_table", False):
                cmd.append("--manage-front-table")
        else:
            joint_script = self.openarm_ws / "src" / "openarm_teleop" / "script" / "send_joint_target.py"
            cmd = [
                self.ros_python,
                str(joint_script),
                "--arm-side",
                self.arm_side,
                "--joints",
                *[str(value) for value in point["joints"]],
                "--publish-hz",
                str(self.config.get("teaching_joint_publish_hz", 50.0)),
                "--move-duration",
                str(self.config.get("teaching_joint_move_duration", 3.0)),
                "--settle-time",
                str(self.config.get("teaching_joint_settle_time", 1.0)),
            ]
        self._run_ros_command(cmd, note, wrap_safe_motion=True)

    def _set_gripper(self, position: float, note: str) -> None:
        action_name = self.gripper_action_names.get(self.arm_side)
        if not action_name:
            raise KeyError(f"No gripper action configured for arm_side={self.arm_side}")
        cmd = [
            "ros2",
            "action",
            "send_goal",
            action_name,
            "control_msgs/action/GripperCommand",
            f"{{command: {{position: {position}, max_effort: {self.config['gripper_effort']}}}}}",
        ]
        self._run_ros_command(cmd, note, wrap_safe_motion=False)

    def _run_ros_command(self, command: list[str], note: str, wrap_safe_motion: bool = False) -> None:
        activate = self.openarm_ws / "scripts" / "activate_openarm_ws.sh"
        command = list(command)
        safe_wrap = bool(wrap_safe_motion and self.safe_motion.get("enabled", False))
        safe_helper = self._repo_root() / "scripts" / "safe_controller_hold.py"
        pre_cmd = [
            self.ros_python,
            str(safe_helper),
            "--mode",
            "prepare-jtc",
            "--arm-side",
            self.arm_side,
            "--hold-duration",
            str(self.safe_motion.get("pre_hold_duration", 1.0)),
            "--publish-hz",
            str(self.safe_motion.get("publish_hz", 50.0)),
        ]
        post_cmd = [
            self.ros_python,
            str(safe_helper),
            "--mode",
            "prepare-jtc",
            "--arm-side",
            self.arm_side,
            "--hold-duration",
            str(self.safe_motion.get("post_hold_duration", 2.0)),
            "--publish-hz",
            str(self.safe_motion.get("publish_hz", 50.0)),
        ]
        def make_shell(parts: list[str]) -> str:
            return (
                f"source {shlex.quote(str(activate))} >/dev/null && "
                + " ".join(shlex.quote(part) for part in parts)
            )

        shell_cmd = make_shell(command)
        self.logger.info("%s | %s", note, shell_cmd)
        if not self.execute_commands:
            return
        if not safe_wrap:
            subprocess.run(["bash", "-lc", shell_cmd], check=True)
            return

        self.logger.info("%s | pre-safe-hold | %s", note, make_shell(pre_cmd))
        subprocess.run(["bash", "-lc", make_shell(pre_cmd)], check=True)
        try:
            subprocess.run(["bash", "-lc", shell_cmd], check=True)
        finally:
            self.logger.info("%s | post-safe-hold | %s", note, make_shell(post_cmd))
            subprocess.run(["bash", "-lc", make_shell(post_cmd)], check=True)

    def describe_skill_target(self, skill_name: str, ctx):
        if skill_name == "move_to_object" and self._has_teaching_point("approach"):
            return {"joint_target_rad": self.teaching_points["approach"]["joints"]}
        if skill_name == "grasp_object" and self._has_teaching_point("grasp"):
            target = {"grasp_joint_target_rad": self.teaching_points["grasp"]["joints"]}
            if self._has_teaching_point("approach"):
                target["approach_joint_target_rad"] = self.teaching_points["approach"]["joints"]
            return target
        if skill_name == "lift_object" and self._has_teaching_point("lift"):
            return {"joint_target_rad": self.teaching_points["lift"]["joints"]}
        if skill_name == "move_to_object" and ctx.object_pose is not None:
            return self._pose_dict(PoseSpec(ctx.object_pose.x, ctx.object_pose.y, self.config.get("approach_z", 0.18)))
        if skill_name == "grasp_object" and ctx.object_pose is not None:
            return {
                "approach_pose": self._pose_dict(
                    PoseSpec(ctx.object_pose.x, ctx.object_pose.y, self.config.get("approach_z", 0.18))
                ),
                "grasp_pose": self._pose_dict(
                    PoseSpec(ctx.object_pose.x, ctx.object_pose.y, self.config.get("grasp_z", 0.11))
                ),
            }
        if skill_name == "lift_object" and ctx.object_pose is not None:
            return self._pose_dict(PoseSpec(ctx.object_pose.x, ctx.object_pose.y, self.config.get("lift_z", 0.22)))
        if skill_name == "move_to_target" and ctx.target_pose is not None:
            return self._pose_dict(
                PoseSpec(
                    ctx.target_pose.x,
                    ctx.target_pose.y,
                    ctx.target_pose.z + self.scene.get("place_clearance_z", 0.10),
                )
            )
        if skill_name == "place_object" and ctx.target_pose is not None:
            if self.scene.get("place_at_clearance_height", False):
                z = ctx.target_pose.z + self.scene.get("place_clearance_z", 0.10)
            else:
                z = ctx.target_pose.z
            return self._pose_dict(PoseSpec(ctx.target_pose.x, ctx.target_pose.y, z))
        return None

    def _pose_dict(self, pose: PoseSpec) -> dict[str, float]:
        return {"x": pose.x, "y": pose.y, "z": pose.z}

    def _validate_pose(self, pose: PoseSpec) -> None:
        bounds = self.config.get("workspace_bounds", {})
        checks = [
            ("x", pose.x, bounds.get("x_min"), bounds.get("x_max")),
            ("y", pose.y, bounds.get("y_min"), bounds.get("y_max")),
            ("z", pose.z, bounds.get("z_min"), bounds.get("z_max")),
        ]
        for axis, value, low, high in checks:
            if low is not None and value < low:
                raise ValueError(f"Pose {axis}={value} is below workspace bound {low}")
            if high is not None and value > high:
                raise ValueError(f"Pose {axis}={value} exceeds workspace bound {high}")

    def _load_teaching_points(self) -> None:
        if not self.teaching_points_file.exists():
            if self.arm_motion_mode == "teaching_points" or self.config.get("moveit_ready_via_side", False):
                raise FileNotFoundError(f"Teaching points file not found: {self.teaching_points_file}")
            self.teaching_points = {}
            return
        payload = yaml.safe_load(self.teaching_points_file.read_text(encoding="utf-8")) or {}
        raw_points = payload.get("teaching_points", {}).get("points") or {}
        teaching_points = {}
        for point_name in ("ready", "observe", "approach", "grasp", "lift"):
            spec = raw_points.get(point_name)
            if not spec:
                continue
            joints_rad = spec.get("joints_rad", {})
            joints = [float(joints_rad[f"joint_{idx}"]) for idx in range(1, 8)]
            teaching_points[point_name] = {"joints": joints}
        self.teaching_points = teaching_points

    def _has_teaching_point(self, point_name: str) -> bool:
        return point_name in self.teaching_points

    def _load_ready_joints(self, pose_name: str) -> list[float]:
        payload = yaml.safe_load(self.teaching_points_file.read_text(encoding="utf-8")) or {}
        raw_points = payload.get("teaching_points", {}).get("points") or {}
        spec = raw_points.get(pose_name)
        if not spec:
            raise KeyError(f"Ready point {pose_name} not found in {self.teaching_points_file}")
        joints_rad = spec.get("joints_rad", {})
        return [float(joints_rad[f"joint_{idx}"]) for idx in range(1, 8)]

    def _read_current_joint_state(self) -> list[float]:
        script = self._repo_root() / "scripts" / "read_current_joint_state.py"
        cmd = [
            self.ros_python,
            str(script),
            "--arm-side",
            self.arm_side,
        ]
        activate = self.openarm_ws / "scripts" / "activate_openarm_ws.sh"
        shell_cmd = (
            f"source {shlex.quote(str(activate))} >/dev/null && "
            + " ".join(shlex.quote(part) for part in cmd)
        )
        result = subprocess.run(
            ["bash", "-lc", shell_cmd],
            check=True,
            capture_output=True,
            text=True,
        )
        payload = json.loads(result.stdout.strip())
        joints = payload["joints"]
        return [float(value) for value in joints]

    def _repo_root(self) -> Path:
        return Path(__file__).resolve().parents[2]
