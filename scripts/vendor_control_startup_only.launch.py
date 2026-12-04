"""Explicit startup-only launch for the isolated historical compatibility build."""

from pathlib import Path
import xml.etree.ElementTree as ET

import yaml
from launch import LaunchDescription
from launch.actions import EmitEvent, RegisterEventHandler
from launch.event_handlers import OnProcessExit, OnProcessStart
from launch.events import Shutdown
from launch_ros.actions import Node


def generate_launch_description():
    root = Path(__file__).resolve().parents[1]
    evidence = root / 'logs/control_provenance_20261022_01'
    description = yaml.safe_load((evidence / 'runtime_launch_params.yaml').read_text())['/**']['ros__parameters']['robot_description']
    tree = ET.fromstring(description)
    allowed = {'arm_type', 'can_interface', 'arm_prefix', 'hand', 'can_fd'}
    for hardware in tree.findall('ros2_control/hardware'):
        plugin = hardware.findtext('plugin')
        if plugin != 'openarm_hardware/OpenArm_v10HW':
            raise RuntimeError('Unexpected hardware plugin in archived runtime model')
        for parameter in list(hardware.findall('param')):
            if parameter.attrib.get('name') not in allowed:
                hardware.remove(parameter)
    for joint in tree.findall('ros2_control/joint'):
        for interface in list(joint.findall('command_interface')):
            if interface.attrib.get('name') == 'impedance_mode':
                joint.remove(interface)
            elif interface.attrib.get('name') not in {'position', 'velocity', 'effort'}:
                raise RuntimeError('Unsupported historical command interface')
    # Geometry, zero offsets and TCP are unchanged; only unsupported HW params removed.
    description = ET.tostring(tree, encoding='unicode')
    config = evidence / 'historical/openarm_bringup/config/v10_controllers/openarm_v10_bimanual_controllers.yaml'
    control = Node(package='controller_manager', executable='ros2_control_node',
                   parameters=[{'robot_description': description}, str(config)], output='screen')
    broadcaster = Node(package='controller_manager', executable='spawner',
                       arguments=['joint_state_broadcaster', '-c', '/controller_manager'], output='screen')
    # No arm/gripper controllers or trajectory publishers are started in this phase.
    return LaunchDescription([
        RegisterEventHandler(OnProcessStart(target_action=control, on_start=[broadcaster])),
        RegisterEventHandler(OnProcessExit(target_action=control, on_exit=[
            EmitEvent(event=Shutdown(reason='Hardware process exited; startup-only test ended'))])),
        control,
    ])
