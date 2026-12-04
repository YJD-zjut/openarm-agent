"""Load the previously tested driver and right-gripper config unconfigured."""
import hashlib
import json
from pathlib import Path
import subprocess

from ament_index_python.packages import get_package_prefix
from launch import LaunchDescription
from launch.actions import OpaqueFunction, DeclareLaunchArgument
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node


def launch_checked(context):
    root = Path(__file__).resolve().parents[1]
    profile = LaunchConfiguration('candidate').perform(context)
    assert profile in ('stage3_right_j1_kp80_20261029', 'stage3_vmax10_left_readonly_20261029')
    workspace = root / 'generated' / profile
    report = json.loads((root / 'logs/existing_gripper_bringup_20261029/manifest.json').read_text())
    original = json.loads((workspace / 'staging/manifest.json').read_text())
    sha = lambda path: hashlib.sha256(Path(path).read_bytes()).hexdigest()
    assert Path(get_package_prefix('openarm_hardware')).resolve() == workspace / 'install/openarm_hardware'
    assert sha(original['library']) == original['library_sha256']
    baseline80 = root / 'generated/stage3_right_j1_kp80_20261029/staging/manifest.json'
    archived80 = json.loads(baseline80.read_text())
    assert report['library'] == archived80['library'] and sha(report['library']) == report['library_sha256'] == archived80['library_sha256']
    assert original['gravity_model_sha256'] == archived80['gravity_model_sha256']
    assert sha(report['config']) == report['config_sha256']
    assert sha(original['gravity_model']) == original['gravity_model_sha256']
    for row in original['source_files']:
        assert sha(workspace / row['path']) == row['sha256']
    assert subprocess.run(['pgrep', '-f', r'^/opt/ros/[^/]+/lib/controller_manager/ros2_control_node( |$)'], capture_output=True).returncode == 1
    for interface in ('can0', 'can1'):
        state = json.loads(subprocess.check_output(['ip', '-details', '-json', 'link', 'show', interface]))[0]
        settings = state['linkinfo']['info_data']
        assert state['txqlen'] == 32 and state['mtu'] == 72 and 'UP' in state['flags']
        assert 'FD' in settings.get('ctrlmode', [])
        assert settings['bittiming']['bitrate'] == 1000000 and settings['data_bittiming']['bitrate'] == 5000000
    return [Node(package='controller_manager', executable='ros2_control_node',
                 parameters=[report['config']], output='screen')]


def generate_launch_description():
    return LaunchDescription([
        DeclareLaunchArgument('candidate', default_value='stage3_right_j1_kp80_20261029',
                              choices=['stage3_right_j1_kp80_20261029', 'stage3_vmax10_left_readonly_20261029']),
        OpaqueFunction(function=launch_checked)])
