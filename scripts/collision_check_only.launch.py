"""MoveIt model services only; no hardware or trajectory execution."""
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
    # MoveItCpp can construct controller clients even when execution is off.
    # This process needs model services only, never robot action bindings.
    parameters.pop("moveit_simple_controller_manager", None)
    parameters["allow_trajectory_execution"] = False
    parameters["moveit_manage_controllers"] = False
    return LaunchDescription([Node(package="moveit_ros_move_group",executable="move_group",
        output="screen",parameters=[parameters])])
