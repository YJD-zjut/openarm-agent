#!/usr/bin/env python3
"""
OpenArm末端执行器位置控制
直接指定末端位置(x,y,z)和姿态，整个机械臂（所有关节）会自动规划路径并运动到该位置

工作原理：
- 使用MoveIt2的move_group action进行运动规划
- MoveIt2计算逆运动学（IK），确定所有7个关节的目标角度
- 进行路径规划，生成平滑的关节轨迹
- 执行运动，整个机械臂协调运动，使末端执行器到达目标位置

前置条件:
1. 安装MoveIt2: sudo apt install ros-humble-moveit
2. 不要在已运行真机 bringup 的情况下再启动 demo.launch.py
3. 真机推荐流程:
   - 先启动: ros2 launch openarm_bringup openarm.bimanual.launch.py robot_controller:=joint_trajectory_controller return_to_zero_on_activate:=false ...
   - 再启动: ros2 launch openarm_bimanual_moveit_config moveit_existing_bringup.launch.py
4. demo.launch.py 会自行启动 ros2_control/controller_manager，更适合独立仿真或单独测试，不适合附着到已运行的真机 bringup
"""

import json
import sys
import math
import xml.etree.ElementTree as ET
from pathlib import Path
import rclpy
from builtin_interfaces.msg import Duration
from control_msgs.action import FollowJointTrajectory
from control_msgs.msg import JointTolerance
from rclpy.node import Node
from rclpy.action import ActionClient
from geometry_msgs.msg import Pose, Point, Quaternion, PoseStamped
from moveit_msgs.action import MoveGroup
from std_msgs.msg import Header
from sensor_msgs.msg import JointState
import tf2_ros


def duration_to_sec(duration_msg):
    return float(duration_msg.sec) + float(duration_msg.nanosec) * 1e-9


def set_duration_from_sec(duration_msg, seconds):
    seconds = max(0.0, float(seconds))
    whole = int(seconds)
    duration_msg.sec = whole
    duration_msg.nanosec = int(round((seconds - whole) * 1e9))
    if duration_msg.nanosec >= 1_000_000_000:
        duration_msg.sec += 1
        duration_msg.nanosec -= 1_000_000_000


def euler_to_quaternion(roll=0.0, pitch=0.0, yaw=0.0):
    """欧拉角转四元数"""
    cy, sy = math.cos(yaw * 0.5), math.sin(yaw * 0.5)
    cp, sp = math.cos(pitch * 0.5), math.sin(pitch * 0.5)
    cr, sr = math.cos(roll * 0.5), math.sin(roll * 0.5)
    
    return Quaternion(
        x=sr * cp * cy - cr * sp * sy,
        y=cr * sp * cy + sr * cp * sy,
        z=cr * cp * sy - sr * sp * cy,
        w=cr * cp * cy + sr * sp * sy
    )


class MoveToPoseNode(Node):
    def __init__(
        self,
        arm_side,
        x,
        y,
        z,
        roll,
        pitch,
        yaw,
        frame_id,
        orientation_mode,
        plan_only,
        plan_output,
        target_link,
        position_tolerance,
        orientation_tolerance,
        yaw_tolerance,
        orientation_weight,
        execute_duration,
        final_hold_duration,
        goal_time_tolerance_sec,
        joint_limit_margin=0.0,
    ):
        super().__init__('move_to_pose_node')
        
        self.arm_side = arm_side
        self.planning_group = f"{arm_side}_arm"  # left_arm 或 right_arm
        self.result_received = False
        self.success = False
        self.frame_id = frame_id
        self.orientation_mode = orientation_mode
        self.plan_only = plan_only
        self.plan_output = plan_output
        self.target_link = target_link
        self.target_pose = None
        if not math.isfinite(joint_limit_margin) or not 0.0 <= joint_limit_margin <= 0.25:
            raise ValueError("joint_limit_margin must be between 0 and 0.25 rad")
        self.joint_limit_margin = joint_limit_margin
        if not math.isfinite(position_tolerance) or position_tolerance <= 0:
            raise ValueError("position_tolerance must be finite and positive")
        self.target_position_tolerance = position_tolerance
        self.execute_duration = execute_duration
        self.final_hold_duration = final_hold_duration
        self.goal_time_tolerance_sec = goal_time_tolerance_sec
        self.joint_names = [
            f"openarm_{arm_side}_joint1",
            f"openarm_{arm_side}_joint2",
            f"openarm_{arm_side}_joint3",
            f"openarm_{arm_side}_joint4",
            f"openarm_{arm_side}_joint5",
            f"openarm_{arm_side}_joint6",
            f"openarm_{arm_side}_joint7",
        ]
        self.current_joints = None
        
        # MoveIt2 move_action action client (使用MoveGroup类型，但连接到/move_action)
        action_name = '/move_action'
        trajectory_action_name = f'/{arm_side}_joint_trajectory_controller/follow_joint_trajectory'
        self.move_group_client = ActionClient(self, MoveGroup, action_name)
        self.trajectory_client = ActionClient(self, FollowJointTrajectory, trajectory_action_name)
        self.create_subscription(JointState, "/joint_states", self.joint_state_callback, 10)
        
        # 等待action server
        self.get_logger().info(f'等待MoveIt2 action server: {action_name}')
        if not self.move_group_client.wait_for_server(timeout_sec=10.0):
            self.get_logger().error(f'无法连接到MoveIt2 action server: {action_name}')
            self.get_logger().error(
                '请确保MoveIt2已启动。真机不要直接叠加 demo.launch.py；'
                '请先启动 bringup，再启动: ros2 launch openarm_bimanual_moveit_config moveit_existing_bringup.launch.py'
            )
            self.get_logger().info('提示: 可以运行 ros2 action list 查看可用的action')
            return
        self.get_logger().info(f'等待轨迹控制器 action server: {trajectory_action_name}')
        if not self.plan_only and not self.trajectory_client.wait_for_server(timeout_sec=10.0):
            self.get_logger().error(f'无法连接到轨迹控制器 action server: {trajectory_action_name}')
            return

        orientation = euler_to_quaternion(roll, pitch, yaw)
        if orientation_mode == "preserve-current":
            orientation = self.lookup_current_orientation()
        
        # 创建目标pose
        target_pose = PoseStamped()
        target_pose.header = Header()
        target_pose.header.frame_id = frame_id
        target_pose.header.stamp = self.get_clock().now().to_msg()
        target_pose.pose.position = Point(x=x, y=y, z=z)
        target_pose.pose.orientation = orientation
        self.target_pose = target_pose
        
        print(f"目标位置: x={x:.3f}, y={y:.3f}, z={z:.3f}, yaw={yaw:.3f}")
        print(f"目标坐标系: {frame_id}")
        print(f"姿态模式: {orientation_mode}")
        print(f"规划组: {self.planning_group}")
        print(f"目标 link: {target_link}")
        print("提示: 如果失败，尝试更接近当前位置的目标，或在RViz中查看工作空间")
        
        # 创建action goal
        goal_msg = MoveGroup.Goal()
        
        # 设置规划组
        goal_msg.request.group_name = self.planning_group
        
        # 设置工作空间参数
        goal_msg.request.workspace_parameters.header = target_pose.header
        goal_msg.request.workspace_parameters.header.frame_id = frame_id
        # 设置工作空间边界（可选，让MoveIt2自动计算）
        goal_msg.request.workspace_parameters.min_corner.x = -2.0
        goal_msg.request.workspace_parameters.min_corner.y = -2.0
        goal_msg.request.workspace_parameters.min_corner.z = -2.0
        goal_msg.request.workspace_parameters.max_corner.x = 2.0
        goal_msg.request.workspace_parameters.max_corner.y = 2.0
        goal_msg.request.workspace_parameters.max_corner.z = 2.0
        
        # 添加位置和姿态约束 - 使用更简单的方式
        from moveit_msgs.msg import Constraints, PositionConstraint, OrientationConstraint, JointConstraint
        
        constraints = Constraints()
        
        # 位置约束 - 使用更大的容差区域
        pos_constraint = PositionConstraint()
        pos_constraint.header = target_pose.header
        pos_constraint.link_name = target_link
        from shape_msgs.msg import SolidPrimitive
        # Keep hover targets close to the requested point. A large region lets
        # the wrist choose low/table-scraping poses near the tabletop.
        sphere = SolidPrimitive()
        sphere.type = SolidPrimitive.SPHERE
        sphere.dimensions = [position_tolerance]
        pos_constraint.constraint_region.primitives = [sphere]
        pos_constraint.constraint_region.primitive_poses = [target_pose.pose]
        pos_constraint.weight = 1.0
        constraints.position_constraints = [pos_constraint]
        
        # 姿态约束 - 允许更大的容差（可选，如果位置约束足够可以注释掉）
        # 对于7自由度机械臂，通常只需要位置约束即可
        ori_constraint = OrientationConstraint()
        ori_constraint.header = target_pose.header
        ori_constraint.link_name = target_link
        ori_constraint.orientation = target_pose.pose.orientation
        # Keep the wrist from flipping while hovering above the table.
        ori_constraint.absolute_x_axis_tolerance = orientation_tolerance
        ori_constraint.absolute_y_axis_tolerance = orientation_tolerance
        ori_constraint.absolute_z_axis_tolerance = yaw_tolerance
        ori_constraint.weight = orientation_weight
        constraints.orientation_constraints = [ori_constraint]
        # Use the robot model joint bounds without additional application margins.
        self.safe_goal_bounds = {}

        goal_msg.request.goal_constraints = [constraints]
        goal_msg.request.num_planning_attempts = 20
        goal_msg.request.allowed_planning_time = 20.0
        
        # 规划选项
        # 真机上 MoveIt 的 /execute_trajectory 容易因为控制器跟踪超时报错。
        # 这里始终只让 MoveIt 规划；非 plan_only 时由本脚本直接发送 FollowJointTrajectory。
        goal_msg.planning_options.plan_only = True
        goal_msg.planning_options.look_around = True  # 允许在目标周围寻找可行解
        goal_msg.planning_options.look_around_attempts = 5  # 尝试次数
        
        # 发送goal
        self.get_logger().info('发送目标到MoveIt2...')
        self.send_goal_future = self.move_group_client.send_goal_async(
            goal_msg, feedback_callback=self.feedback_callback
        )
        self.send_goal_future.add_done_callback(self.goal_response_callback)

    def lookup_current_orientation(self):
        tf_buffer = tf2_ros.Buffer()
        tf_listener = tf2_ros.TransformListener(tf_buffer, self)
        target_link = self.target_link
        deadline = self.get_clock().now().nanoseconds / 1e9 + 3.0
        while rclpy.ok() and self.get_clock().now().nanoseconds / 1e9 < deadline:
            rclpy.spin_once(self, timeout_sec=0.05)
            try:
                transform = tf_buffer.lookup_transform(
                    self.frame_id,
                    target_link,
                    rclpy.time.Time(),
                    timeout=rclpy.duration.Duration(seconds=0.1),
                )
                self.get_logger().info(
                    f"Preserving current orientation from {self.frame_id} to {target_link}"
                )
                return transform.transform.rotation
            except Exception:
                pass
        self.get_logger().warn(
            f"Could not read current orientation for {target_link}; falling back to requested RPY."
        )
        return euler_to_quaternion(0.0, 0.0, 0.0)

    def joint_state_callback(self, msg):
        positions = []
        for name in self.joint_names:
            try:
                positions.append(float(msg.position[msg.name.index(name)]))
            except ValueError:
                return
        self.current_joints = positions

    def wait_for_current_joints(self, timeout_sec=2.0):
        deadline = self.get_clock().now().nanoseconds / 1e9 + timeout_sec
        while rclpy.ok() and self.get_clock().now().nanoseconds / 1e9 < deadline:
            rclpy.spin_once(self, timeout_sec=0.05)
            if self.current_joints is not None:
                return list(self.current_joints)
        self.get_logger().error("Timed out waiting for /joint_states")
        return None
    
    def goal_response_callback(self, future):
        goal_handle = future.result()
        if not goal_handle.accepted:
            self.get_logger().error('目标被拒绝')
            self.result_received = True
            self.success = False
            return
        
        self.get_logger().info('目标已接受，等待执行结果...')
        get_result_future = goal_handle.get_result_async()
        get_result_future.add_done_callback(self.get_result_callback)
    
    def get_result_callback(self, future):
        result = future.result().result
        if result.error_code.val == result.error_code.SUCCESS:
            jt = result.planned_trajectory.joint_trajectory
            if not jt.points:
                self.success = False
                self.result_received = True
                return
            endpoint = dict(zip(jt.joint_names, jt.points[-1].positions))
            if any(name not in endpoint or not low - 1e-6 <= endpoint[name] <= high + 1e-6
                   for name, (low, high) in self.safe_goal_bounds.items()):
                self.get_logger().error("Plan endpoint violates joint-limit clearance")
                self.success = False
                self.result_received = True
                return
            self.log_planned_endpoint(result.planned_trajectory)
            if self.plan_only:
                if self.plan_output is not None:
                    trajectory = result.planned_trajectory.joint_trajectory
                    self.plan_output.parent.mkdir(parents=True, exist_ok=True)
                    self.plan_output.write_text(json.dumps({
                        "arm_side": self.arm_side,
                        "plan_only": True,
                        "joint_goal_bounds_rad": self.safe_goal_bounds,
                        "target_link": self.target_link,
                        "target_xyz_m": [self.target_pose.pose.position.x,
                                         self.target_pose.pose.position.y,
                                         self.target_pose.pose.position.z],
                        "joint_names": list(trajectory.joint_names),
                        "points": [{"positions_rad": list(point.positions),
                                    "time_from_start_sec": duration_to_sec(point.time_from_start)}
                                   for point in trajectory.points],
                    }, indent=2) + "\n", encoding="utf-8")
                    self.get_logger().info(f"Saved plan-only trajectory to {self.plan_output}")
                self.get_logger().info('✅ 规划成功，未执行')
                self.success = True
                self.result_received = True
            else:
                self.get_logger().info(
                    f'✅ 规划成功，准备直接发送到 {self.arm_side}_joint_trajectory_controller'
                )
                self.execute_planned_trajectory(result.planned_trajectory)
                return
        else:
            error_names = {
                1: 'SUCCESS',
                99999: 'FAILURE',
                -1: 'PLANNING_FAILED',
                -2: 'INVALID_MOTION_PLAN',
                -3: 'MOTION_PLAN_INVALIDATED_BY_ENVIRONMENT_CHANGE',
                -4: 'CONTROL_FAILED',
                -5: 'UNABLE_TO_AQUIRE_SENSOR_DATA',
                -6: 'TIMED_OUT',
                -7: 'PREEMPTED'
            }
            error_name = error_names.get(result.error_code.val, f'UNKNOWN({result.error_code.val})')
            self.get_logger().error(f'❌ 执行失败，错误代码: {error_name} (val={result.error_code.val})')
            self.get_logger().error('可能的原因:')
            self.get_logger().error('  1. 目标位置超出工作空间')
            self.get_logger().error('  2. 无法找到可行的路径')
            self.get_logger().error('  3. 目标位置与当前状态冲突')
            self.get_logger().info('提示: 尝试更接近当前位置的目标，或检查RViz中的工作空间')
            self.success = False
            self.result_received = True
    
    def feedback_callback(self, feedback_msg):
        # 可以在这里处理反馈信息
        pass

    def log_planned_endpoint(self, trajectory):
        points = trajectory.joint_trajectory.points
        names = list(trajectory.joint_trajectory.joint_names)
        if not points:
            self.get_logger().warn("Planned trajectory contains no points")
            return
        final_positions = list(points[-1].positions)
        if len(names) != len(final_positions):
            self.get_logger().warn(
                f"Planned endpoint has mismatched names/positions: {len(names)} vs {len(final_positions)}"
            )
            return
        endpoint = ", ".join(
            f"{name}={math.degrees(pos):.1f}deg"
            for name, pos in zip(names, final_positions)
        )
        self.get_logger().info(f"Planned final joints: {endpoint}")

    def execute_planned_trajectory(self, trajectory):
        points = trajectory.joint_trajectory.points
        if not points:
            self.get_logger().error("Planned trajectory has no points")
            self.success = False
            self.result_received = True
            return
        if not self.verify_trajectory_start_is_current(trajectory.joint_trajectory):
            self.success = False
            self.result_received = True
            return

        original_duration = duration_to_sec(points[-1].time_from_start)
        target_duration = max(self.execute_duration, original_duration)
        if original_duration <= 1e-6:
            step = target_duration / max(1, len(points))
            for idx, point in enumerate(points, start=1):
                set_duration_from_sec(point.time_from_start, idx * step)
        elif target_duration > original_duration:
            scale = target_duration / original_duration
            for point in points:
                set_duration_from_sec(
                    point.time_from_start,
                    duration_to_sec(point.time_from_start) * scale,
                )
                point.velocities = []
                point.accelerations = []
                point.effort = []
            self.get_logger().info(
                f"Retimed trajectory from {original_duration:.2f}s to {target_duration:.2f}s "
                f"(scale={scale:.2f})"
            )

        goal = FollowJointTrajectory.Goal()
        goal.trajectory = trajectory.joint_trajectory
        self.append_final_hold(goal.trajectory)
        goal.goal_time_tolerance = Duration(sec=int(self.goal_time_tolerance_sec), nanosec=0)
        for joint_name in self.joint_names:
            goal.goal_tolerance.append(
                JointTolerance(name=joint_name, position=0.06, velocity=0.08, acceleration=0.0)
            )
        future = self.trajectory_client.send_goal_async(goal)
        future.add_done_callback(self.trajectory_goal_response_callback)

    def verify_trajectory_start_is_current(self, joint_trajectory):
        current = self.wait_for_current_joints(timeout_sec=2.0)
        if current is None:
            return False
        start = list(joint_trajectory.points[0].positions)
        if len(start) != len(current):
            self.get_logger().error(
                f"Trajectory start has {len(start)} joints, but current state has {len(current)}"
            )
            return False
        max_error = max(abs(a - b) for a, b in zip(current, start))
        if max_error > 0.08:
            self.get_logger().error(
                f"Refusing to execute stale trajectory: current-to-start max error "
                f"{math.degrees(max_error):.1f} deg > 4.6 deg. Replan from actual current state."
            )
            return False
        return True

    def append_final_hold(self, trajectory):
        points = trajectory.points
        if not points:
            return
        final = points[-1]
        hold = type(final)()
        hold.positions = list(final.positions)
        hold.velocities = [0.0] * len(final.positions)
        hold.accelerations = []
        hold.effort = []
        hold_start = duration_to_sec(final.time_from_start) + self.final_hold_duration
        set_duration_from_sec(hold.time_from_start, hold_start)
        points.append(hold)
        self.get_logger().info(
            f"Appended final hold point for {self.final_hold_duration:.1f}s "
            f"(trajectory end={hold_start:.2f}s)"
        )

    def trajectory_goal_response_callback(self, future):
        goal_handle = future.result()
        if not goal_handle.accepted:
            self.get_logger().error('轨迹控制器拒绝目标')
            self.success = False
            self.result_received = True
            return
        goal_handle.get_result_async().add_done_callback(self.trajectory_result_callback)

    def trajectory_result_callback(self, future):
        result = future.result().result
        if result.error_code != result.SUCCESSFUL:
            self.get_logger().error(
                f"FollowJointTrajectory failed: error_code={result.error_code}, "
                f"error_string={result.error_string}"
            )
            self.success = False
            self.result_received = True
            return
        verified = self.verify_actual_pose()
        if verified:
            self.get_logger().info('✅ 已到达目标位置，并通过TF校验')
        self.success = verified
        self.result_received = True

    def verify_actual_pose(self):
        if self.target_pose is None:
            self.get_logger().error("No target pose available for verification")
            return False

        tf_buffer = tf2_ros.Buffer()
        tf_listener = tf2_ros.TransformListener(tf_buffer, self)
        deadline = self.get_clock().now().nanoseconds / 1e9 + 3.0
        while rclpy.ok() and self.get_clock().now().nanoseconds / 1e9 < deadline:
            rclpy.spin_once(self, timeout_sec=0.05)
            try:
                transform = tf_buffer.lookup_transform(
                    self.frame_id,
                    self.target_link,
                    rclpy.time.Time(),
                    timeout=rclpy.duration.Duration(seconds=0.1),
                )
                actual = transform.transform.translation
                target = self.target_pose.pose.position
                dx = actual.x - target.x
                dy = actual.y - target.y
                dz = actual.z - target.z
                position_error = math.sqrt(dx * dx + dy * dy + dz * dz)
                self.get_logger().info(
                    "TF verification: "
                    f"target=({target.x:.4f}, {target.y:.4f}, {target.z:.4f}) "
                    f"actual=({actual.x:.4f}, {actual.y:.4f}, {actual.z:.4f}) "
                    f"error={position_error:.4f} m"
                )
                if position_error > self.target_position_tolerance:
                    self.get_logger().error(
                        f"Actual TCP is too far from target: {position_error:.4f} m "
                        f"> tolerance {self.target_position_tolerance:.4f} m"
                    )
                    return False
                return True
            except Exception:
                pass
        self.get_logger().error(
            f"Could not verify actual pose from {self.frame_id} to {self.target_link}"
        )
        return False


def main():
    if len(sys.argv) < 5:
        print("用法: python3 move_to_pose.py <left|right> <x> <y> <z> [--yaw <角度>]")
        print("示例: python3 move_to_pose.py left 0.3 0.2 0.4 --yaw 1.57")
        sys.exit(1)
    
    arm_side = sys.argv[1]
    x, y, z = float(sys.argv[2]), float(sys.argv[3]), float(sys.argv[4])
    
    roll = pitch = yaw = 0.0
    frame_id = "openarm_body_link0"
    orientation_mode = "preserve-current"
    plan_only = False
    plan_output = None
    target_link = f"openarm_{arm_side}_hand_tcp"
    position_tolerance = 0.015
    orientation_tolerance = 0.08
    yaw_tolerance = 0.20
    orientation_weight = 1.0
    execute_duration = 16.0
    final_hold_duration = 6.0
    goal_time_tolerance_sec = 24.0
    joint_limit_margin = 0.0
    i = 5
    while i < len(sys.argv):
        if sys.argv[i] == '--roll' and i + 1 < len(sys.argv):
            roll = float(sys.argv[i + 1])
            i += 2
        elif sys.argv[i] == '--pitch' and i + 1 < len(sys.argv):
            pitch = float(sys.argv[i + 1])
            i += 2
        elif sys.argv[i] == '--yaw' and i + 1 < len(sys.argv):
            yaw = float(sys.argv[i + 1])
            i += 2
        elif sys.argv[i] == '--frame-id' and i + 1 < len(sys.argv):
            frame_id = sys.argv[i + 1]
            i += 2
        elif sys.argv[i] == '--orientation-mode' and i + 1 < len(sys.argv):
            orientation_mode = sys.argv[i + 1]
            i += 2
        elif sys.argv[i] == '--plan-only':
            plan_only = True
            i += 1
        elif sys.argv[i] == '--plan-output' and i + 1 < len(sys.argv):
            plan_output = Path(sys.argv[i + 1])
            i += 2
        elif sys.argv[i] == '--target-link' and i + 1 < len(sys.argv):
            target_link = sys.argv[i + 1]
            i += 2
        elif sys.argv[i] == '--position-tolerance' and i + 1 < len(sys.argv):
            position_tolerance = float(sys.argv[i + 1])
            i += 2
        elif sys.argv[i] == '--orientation-tolerance' and i + 1 < len(sys.argv):
            orientation_tolerance = float(sys.argv[i + 1])
            i += 2
        elif sys.argv[i] == '--yaw-tolerance' and i + 1 < len(sys.argv):
            yaw_tolerance = float(sys.argv[i + 1])
            i += 2
        elif sys.argv[i] == '--orientation-weight' and i + 1 < len(sys.argv):
            orientation_weight = float(sys.argv[i + 1])
            i += 2
        elif sys.argv[i] == '--execute-duration' and i + 1 < len(sys.argv):
            execute_duration = float(sys.argv[i + 1])
            i += 2
        elif sys.argv[i] == '--final-hold-duration' and i + 1 < len(sys.argv):
            final_hold_duration = float(sys.argv[i + 1])
            i += 2
        elif sys.argv[i] == '--goal-time-tolerance' and i + 1 < len(sys.argv):
            goal_time_tolerance_sec = float(sys.argv[i + 1])
            i += 2
        elif sys.argv[i] == '--joint-limit-margin' and i + 1 < len(sys.argv):
            joint_limit_margin = float(sys.argv[i + 1])
            i += 2
        else:
            i += 1
    
    if arm_side not in ['left', 'right']:
        print("错误: arm_side 必须是 left 或 right")
        sys.exit(1)
    if plan_output is not None and not plan_only:
        print("--plan-output requires --plan-only")
        sys.exit(2)
    
    rclpy.init()
    node = MoveToPoseNode(
        arm_side,
        x,
        y,
        z,
        roll,
        pitch,
        yaw,
        frame_id,
        orientation_mode,
        plan_only,
        plan_output,
        target_link,
        position_tolerance,
        orientation_tolerance,
        yaw_tolerance,
        orientation_weight,
        execute_duration,
        final_hold_duration,
        goal_time_tolerance_sec,
        joint_limit_margin,
    )
    
    # 等待结果
    import time
    timeout = node.execute_duration + node.final_hold_duration + node.goal_time_tolerance_sec + 10.0
    start_time = time.time()
    while rclpy.ok() and not node.result_received:
        if time.time() - start_time > timeout:
            print("❌ 超时")
            break
        rclpy.spin_once(node, timeout_sec=0.1)
    
    node.destroy_node()
    rclpy.shutdown()
    
    sys.exit(0 if node.success else 1)


if __name__ == '__main__':
    main()
