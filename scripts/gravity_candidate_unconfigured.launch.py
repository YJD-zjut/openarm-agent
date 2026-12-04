"""Load the sealed gravity candidate unconfigured; never enable or spawn controllers."""
import hashlib
import json
from pathlib import Path
import subprocess

from ament_index_python.packages import get_package_prefix
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, OpaqueFunction
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node


def load_candidate(context):
    root = Path(__file__).resolve().parents[1]
    profile = LaunchConfiguration('candidate').perform(context)
    assert profile in ('stage3_gravity_only_20261027', 'stage3_gravity_j4_kp5808_20261027', 'stage3_gravity_j6_kp20_20261027', 'stage3_right_vmax10_20261029', 'stage3_vmax10_left_readonly_20261029', 'stage3_right_j1_kp80_20261029', 'stage3_gripper_hold_actual_20261029', 'stage3_gripper_hold_raw_v2_20261029')
    workspace = root / 'generated' / profile
    manifest = json.loads((workspace / 'staging/manifest.json').read_text())
    assert Path(get_package_prefix('openarm_hardware')).resolve() == workspace / 'install/openarm_hardware'
    assert subprocess.run(['pgrep', '-f', r'^/opt/ros/[^/]+/lib/controller_manager/ros2_control_node( |$)'], capture_output=True).returncode == 1
    for interface in ('can0', 'can1'):
        state = json.loads(subprocess.check_output(['ip', '-details', '-json', 'link', 'show', interface]))[0]
        assert state['txqlen'] == 32 and state['mtu'] == 72 and 'UP' in state['flags'], 'Restore reviewed CAN-FD queue configuration before loading'
        assert 'FD' in state['linkinfo']['info_data'].get('ctrlmode', []), 'CAN-FD required'
        settings = state['linkinfo']['info_data']
        assert settings['bittiming']['bitrate'] == 1000000
        assert settings['data_bittiming']['bitrate'] == 5000000
    config = workspace / 'staging/gravity_on_unconfigured.yaml'
    for path, expected in [(Path(manifest['library']), manifest['library_sha256']),
                           (config, manifest['configs'][config.name]),
                           (Path(manifest['gravity_model']), manifest['gravity_model_sha256'])]:
        assert hashlib.sha256(path.read_bytes()).hexdigest() == expected
    for row in manifest['source_files']:
        assert hashlib.sha256((workspace / row['path']).read_bytes()).hexdigest() == row['sha256']
    return [Node(package='controller_manager', executable='ros2_control_node',
                 parameters=[str(config)], output='screen')]


def generate_launch_description():
    return LaunchDescription([
        DeclareLaunchArgument('candidate', default_value='stage3_gravity_only_20261027',
                              choices=['stage3_gravity_only_20261027', 'stage3_gravity_j4_kp5808_20261027', 'stage3_gravity_j6_kp20_20261027', 'stage3_right_vmax10_20261029', 'stage3_vmax10_left_readonly_20261029', 'stage3_right_j1_kp80_20261029', 'stage3_gripper_hold_actual_20261029', 'stage3_gripper_hold_raw_v2_20261029']),
        OpaqueFunction(function=load_candidate)])
