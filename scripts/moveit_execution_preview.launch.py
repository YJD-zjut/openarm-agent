"""MoveIt execution server configuration; hardware controller activation is separate."""
import os
from pathlib import Path
from launch import LaunchDescription
from launch_ros.actions import Node
from moveit_configs_utils import MoveItConfigsBuilder


def generate_launch_description():
    config=MoveItConfigsBuilder("openarm",package_name="openarm_bimanual_moveit_config").to_moveit_configs()
    parameters = config.to_dict()
    model = os.environ.get("OPENARM_PLANNING_URDF")
    if model:
        parameters["robot_description"] = Path(model).read_text()
    from pathlib import Path
    parameters["robot_description"] = Path(
        "/home/yjd/openarm_skill_graph_demo/generated/v10_bimanual_stock_gravity.urdf").read_text()
    parameters["allow_trajectory_execution"] = True
    parameters["moveit_manage_controllers"] = False
    # Operator-approved start admission for retained six-dimensional compensation.
    # Does not alter joint limits, collision checks or in-motion tolerances.
    parameters["trajectory_execution.allowed_start_tolerance"] = 0.08
    parameters["moveit_simple_controller_manager"] = {
        "controller_names": ["right_joint_trajectory_controller"],
        "right_joint_trajectory_controller": {
            "type": "FollowJointTrajectory", "action_ns": "follow_joint_trajectory",
            "default": True,
            "joints": [f"openarm_right_joint{i}" for i in range(1,8)]}}
    return LaunchDescription([Node(package="moveit_ros_move_group",executable="move_group",
        output="screen",parameters=[parameters])])
