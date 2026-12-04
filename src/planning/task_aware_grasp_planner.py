from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

import numpy as np
from scipy.spatial.transform import Rotation

from skills.reorient_cube import plan_reorientation


Pose = np.ndarray
IKSolver = Callable[[Pose, np.ndarray], np.ndarray | None]
CollisionCheck = Callable[[Pose, Pose, str], bool]
PathCheck = Callable[[tuple[Pose, ...], tuple[np.ndarray, ...]], bool]


@dataclass(frozen=True)
class BlockPose:
    position: np.ndarray
    quaternion_xyzw: np.ndarray | None
    yaw_uncertainty_rad: float = np.pi / 4

    @classmethod
    def from_observation(cls, observation: dict) -> "BlockPose":
        if not observation.get("center_valid", False):
            raise ValueError("cube center has not been validated")
        if not observation.get("base_frame_verified", False):
            raise ValueError("camera-to-base transform has not been verified for this setup")
        if "grasp_orientation_uncertainty_deg" not in observation:
            raise ValueError("observation must state grasp orientation uncertainty")
        return cls(
            position=np.asarray(observation["center_base_xyz"], dtype=float),
            quaternion_xyzw=(None if observation.get("quaternion_base_block_xyzw") is None
                             else np.asarray(observation["quaternion_base_block_xyzw"], dtype=float)),
            yaw_uncertainty_rad=np.deg2rad(float(observation["grasp_orientation_uncertainty_deg"])),
        )

    def transform(self) -> Pose:
        position = np.asarray(self.position, dtype=float)
        if self.quaternion_xyzw is None:
            raise ValueError("cube face directions are unknown; center-only detection cannot define a side grasp")
        quaternion = np.asarray(self.quaternion_xyzw, dtype=float)
        if position.shape != (3,) or quaternion.shape != (4,) or not np.all(np.isfinite(position)) or not np.all(np.isfinite(quaternion)):
            raise ValueError("block pose must contain finite XYZ and XYZW quaternion")
        if not np.isclose(np.linalg.norm(quaternion), 1.0, atol=1e-3):
            raise ValueError("block quaternion must be normalized")
        if not np.isfinite(self.yaw_uncertainty_rad) or not 0 <= self.yaw_uncertainty_rad <= np.pi / 4:
            raise ValueError("yaw_uncertainty_rad must be within [0, 45 degrees]")
        transform = np.eye(4)
        transform[:3, :3] = Rotation.from_quat(quaternion).as_matrix()
        transform[:3, 3] = position
        return transform


@dataclass(frozen=True)
class RobotState:
    joints: np.ndarray
    joint_lower: np.ndarray
    joint_upper: np.ndarray
    tcp_pose: Pose
    workspace_min: np.ndarray
    workspace_max: np.ndarray
    table_z_m: float
    max_gripper_opening_m: float
    grasp_center_verified: bool = False
    ik_solver: IKSolver | None = None
    collision_check: CollisionCheck | None = None
    path_check: PathCheck | None = None


@dataclass(frozen=True)
class GraspPlan:
    grasp_axis: str
    grasp_pose: Pose
    pregrasp_pose: Pose
    lift_pose: Pose
    post_grasp_pose: Pose
    attachment_face_local: np.ndarray
    attachment_face_world: np.ndarray
    score: float
    valid: bool
    reason: str
    joint_waypoints: tuple[np.ndarray, ...] = ()
    reorientation_required: bool = False
    reorientation_angle_rad: float = 0.0


class TaskAwareGraspPlanner:
    """Plan a right-arm grasp for an anonymous magnetic cube, without motion execution."""

    AXES = ("X", "Y", "Z")

    def __init__(self, *, block_size_m: float = 0.05, tcp_to_grasp_center: np.ndarray | None = None,
                 pregrasp_offset_m: float = 0.08, lift_m: float = 0.12,
                 opening_margin_m: float = 0.005, table_clearance_m: float = 0.005,
                 fingertip_beyond_tcp_m: float = 0.029,
                 max_yaw_uncertainty_rad: float = np.deg2rad(8.0),
                 reorientation_tolerance_rad: float = np.deg2rad(5.0)):
        self.block_size_m = float(block_size_m)
        self.tcp_to_grasp_center = None if tcp_to_grasp_center is None else np.asarray(tcp_to_grasp_center, dtype=float)
        self.pregrasp_offset_m = float(pregrasp_offset_m)
        self.lift_m = float(lift_m)
        self.opening_margin_m = float(opening_margin_m)
        self.table_clearance_m = float(table_clearance_m)
        self.fingertip_beyond_tcp_m = float(fingertip_beyond_tcp_m)
        self.max_yaw_uncertainty_rad = float(max_yaw_uncertainty_rad)
        self.reorientation_tolerance_rad = float(reorientation_tolerance_rad)
        if min(self.block_size_m, self.pregrasp_offset_m, self.lift_m) <= 0 or min(self.opening_margin_m, self.table_clearance_m, self.fingertip_beyond_tcp_m) < 0:
            raise ValueError("invalid cube or clearance dimensions")
        if (not np.isfinite(self.max_yaw_uncertainty_rad) or self.max_yaw_uncertainty_rad < 0
                or not np.isfinite(self.reorientation_tolerance_rad) or self.reorientation_tolerance_rad < 0):
            raise ValueError("invalid orientation tolerances")
        if self.tcp_to_grasp_center is not None and (self.tcp_to_grasp_center.shape != (3,) or not np.all(np.isfinite(self.tcp_to_grasp_center))):
            raise ValueError("tcp_to_grasp_center must be a finite XYZ offset")

    @staticmethod
    def _direction(direction: np.ndarray) -> np.ndarray:
        value = np.asarray(direction, dtype=float)
        if value.shape != (3,) or not np.all(np.isfinite(value)) or not np.isclose(np.linalg.norm(value), 1.0, atol=1e-6):
            raise ValueError("attachment_direction must be a unit lattice direction")
        if not np.isclose(np.max(np.abs(value)), 1.0, atol=1e-6):
            raise ValueError("attachment_direction must be axis aligned in the base frame")
        return value

    @staticmethod
    def check_attachment_clearance(grasp_axis_local: np.ndarray, attachment_face_local: np.ndarray) -> bool:
        return abs(float(np.dot(grasp_axis_local, attachment_face_local))) < 1e-6

    def _preferred_face(self, block: Pose, direction: np.ndarray) -> np.ndarray:
        desired = -direction
        faces = [sign * np.eye(3)[axis] for axis in range(3) for sign in (1, -1)]
        return max(faces, key=lambda face: float(np.dot(block[:3, :3] @ face, desired)))

    def _candidate(self, block: Pose, face: np.ndarray, axis: int, approach: np.ndarray,
                   direction: np.ndarray, state: RobotState, yaw_uncertainty_rad: float) -> GraspPlan:
        closing = block[:3, axis]
        y_axis = closing / np.linalg.norm(closing)
        z_axis = approach / np.linalg.norm(approach)
        x_axis = np.cross(y_axis, z_axis)
        tcp_rotation = np.column_stack((x_axis, y_axis, z_axis))
        grasp = np.eye(4)
        grasp[:3, :3] = tcp_rotation
        grasp[:3, 3] = block[:3, 3] - tcp_rotation @ self.tcp_to_grasp_center
        pregrasp = grasp.copy()
        pregrasp[:3, 3] -= z_axis * self.pregrasp_offset_m

        lift_block = block.copy()
        lift_block[2, 3] += self.lift_m
        tcp_to_block = np.linalg.inv(grasp) @ block
        lift = lift_block @ np.linalg.inv(tcp_to_block)
        reorientation = plan_reorientation(
            lift, lift_block, face, direction, tolerance_rad=self.reorientation_tolerance_rad,
        )
        post, post_block = reorientation.post_grasp_pose, reorientation.post_block_pose
        poses = (pregrasp, grasp, lift, post)
        blocks = (block, block, lift_block, post_block)

        reason = "ok"
        joints: list[np.ndarray] = []
        if state.max_gripper_opening_m < self.block_size_m + self.opening_margin_m:
            reason = "gripper_opening"
        elif yaw_uncertainty_rad > self.max_yaw_uncertainty_rad:
            reason = "face_direction_uncertain"
        elif not state.grasp_center_verified:
            reason = "grasp_center_unverified"
        elif any(np.any(p[:3, 3] < state.workspace_min) or np.any(p[:3, 3] > state.workspace_max) for p in poses):
            reason = "workspace_bounds"
        elif pregrasp[2, 3] < state.table_z_m + self.table_clearance_m:
            reason = "pregrasp_below_table"
        elif any((pose[:3, 3] + pose[:3, 2] * self.fingertip_beyond_tcp_m)[2]
                 < state.table_z_m + self.table_clearance_m for pose in poses):
            reason = "fingertip_below_table"
        elif post_block[2, 3] - np.sqrt(3) * self.block_size_m / 2 < state.table_z_m + self.table_clearance_m:
            reason = "post_grasp_table_clearance"
        elif min(p[2, 3] for p in (block, lift_block)) < state.table_z_m + self.block_size_m / 2 - 0.003:
            reason = "block_below_table"
        elif state.ik_solver is None or state.collision_check is None or state.path_check is None:
            reason = "execution_checks_missing"
        else:
            seed = np.asarray(state.joints, dtype=float)
            for pose in poses:
                solution = state.ik_solver(pose, seed)
                if solution is None:
                    reason = "ik_failed"
                    break
                seed = np.asarray(solution, dtype=float)
                if seed.shape != state.joints.shape or not np.all(np.isfinite(seed)):
                    reason = "invalid_ik_solution"
                    break
                if np.any(seed < state.joint_lower) or np.any(seed > state.joint_upper):
                    reason = "joint_limits"
                    break
                joints.append(seed.copy())
            if reason == "ok" and not all(state.collision_check(tcp, cube, phase) for tcp, cube, phase in zip(poses, blocks, ("pregrasp", "grasp", "lift", "post_grasp"))):
                reason = "collision"
            if reason == "ok" and not state.path_check((state.tcp_pose, *poses), (state.joints, *joints)):
                reason = "path_collision"

        rotation_cost = reorientation.rotation_angle_rad
        travel = float(np.linalg.norm(pregrasp[:3, 3] - state.tcp_pose[:3, 3]))
        joint_cost = sum(float(np.linalg.norm(b - a)) for a, b in zip((state.joints, *joints), joints))
        # A downward approach is usually preferable for a cube resting on a table.
        top_approach = max(0.0, -float(z_axis[2]))
        score = 2.0 * top_approach - rotation_cost - travel - 0.1 * joint_cost
        return GraspPlan(self.AXES[axis], grasp, pregrasp, lift, post, face.copy(),
                         -direction.copy(), score, reason == "ok", reason, tuple(joints),
                         reorientation.required, reorientation.rotation_angle_rad)

    def plan_candidates(self, block_pose: BlockPose, attachment_direction: np.ndarray,
                        robot_state: RobotState) -> list[GraspPlan]:
        block = block_pose.transform()
        direction = self._direction(attachment_direction)
        joints = np.asarray(robot_state.joints, dtype=float)
        joint_lower = np.asarray(robot_state.joint_lower, dtype=float)
        joint_upper = np.asarray(robot_state.joint_upper, dtype=float)
        tcp = np.asarray(robot_state.tcp_pose, dtype=float)
        lower = np.asarray(robot_state.workspace_min, dtype=float)
        upper = np.asarray(robot_state.workspace_max, dtype=float)
        if (joints.shape != (7,) or joint_lower.shape != (7,) or joint_upper.shape != (7,)
                or tcp.shape != (4, 4) or lower.shape != (3,) or upper.shape != (3,)
                or not all(np.all(np.isfinite(item)) for item in (joints, joint_lower, joint_upper, tcp, lower, upper))
                or np.any(lower >= upper) or np.any(joint_lower >= joint_upper)
                or np.any(joints < joint_lower) or np.any(joints > joint_upper)
                or not np.isfinite(robot_state.table_z_m) or not np.isfinite(robot_state.max_gripper_opening_m)):
            raise ValueError("robot state must contain finite right-arm joints, TCP and workspace bounds")
        if self.tcp_to_grasp_center is None:
            raise ValueError("original gripper TCP-to-grasp-center offset must be provided")
        face = self._preferred_face(block, direction)
        candidates = []
        for axis in range(3):
            local_axis = np.eye(3)[axis]
            if not self.check_attachment_clearance(local_axis, face):
                continue
            for approach_axis in range(3):
                if approach_axis == axis:
                    continue
                for sign in (-1, 1):
                    approach = sign * block[:3, approach_axis]
                    if np.dot(approach, block[:3, :3] @ face) < -0.5:
                        continue
                    candidates.append(self._candidate(
                        block, face, axis, approach, direction, robot_state, block_pose.yaw_uncertainty_rad,
                    ))
        return sorted(candidates, key=lambda plan: (plan.valid, plan.score), reverse=True)

    def plan_grasp(self, block_pose: BlockPose, attachment_direction: np.ndarray,
                   robot_state: RobotState) -> GraspPlan:
        candidates = self.plan_candidates(block_pose, attachment_direction, robot_state)
        if not candidates:
            raise RuntimeError("no grasp candidates keep the attachment face free")
        return candidates[0]
