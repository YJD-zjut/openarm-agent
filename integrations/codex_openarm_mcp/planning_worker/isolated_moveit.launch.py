"""Private planning domain only. Never launches hardware, controllers or execution."""
import os
from pathlib import Path
from launch import LaunchDescription
from launch_ros.actions import Node
from moveit_configs_utils import MoveItConfigsBuilder


def generate_launch_description():
    if os.environ.get('ROS_DOMAIN_ID') != '73' or os.environ.get('ROS_LOCALHOST_ONLY') != '1':
        raise RuntimeError('Isolated planning domain required')
    root = Path(__file__).resolve().parents[3]
    cfg = MoveItConfigsBuilder('openarm', package_name='openarm_bimanual_moveit_config').to_moveit_configs()
    params = cfg.to_dict()
    params['robot_description'] = (root/'baselines/20261130_agent_grasp_lift_v1/snapshot/project/generated/v10_bimanual_stock_gravity.urdf').read_text()
    params.update(allow_trajectory_execution=False, moveit_manage_controllers=False,
        disable_capabilities='move_group/MoveGroupMoveAction move_group/MoveGroupExecuteTrajectoryAction',
        planning_pipelines=['ompl'], default_planning_pipeline='ompl',
        publish_planning_scene=False, publish_geometry_updates=False,
        publish_state_updates=False, publish_transforms_updates=False)
    for key in ('sensors','default_sensor','kinect_depthimage','moveit_simple_controller_manager'):
        params.pop(key, None)
    return LaunchDescription([Node(executable=str(root/'integrations/codex_openarm_mcp/planning_worker/build/openarm_planning_host'),
        namespace='openarm_mcp_planning', output='screen', parameters=[params])])
