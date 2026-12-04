"""Load reviewed factory hardware unconfigured; never configure or activate it."""
import hashlib
import json
from pathlib import Path
import xml.etree.ElementTree as ET

from ament_index_python.packages import get_package_prefix
from launch import LaunchDescription
from launch_ros.actions import Node
import yaml


def generate_launch_description():
    root = Path(__file__).resolve().parents[1]
    staging = root / 'generated/vendor_staging_20261023'
    manifest = json.loads((staging / 'manifest.json').read_text())
    expected = root / 'generated/vendor_new_source_20261022/install/openarm_hardware'
    if Path(get_package_prefix('openarm_hardware')).resolve() != expected.resolve():
        raise RuntimeError('Wrong hardware overlay; use the isolated vendor installation')
    library = Path(manifest['library'])
    if hashlib.sha256(library.read_bytes()).hexdigest() != manifest['library_sha256']:
        raise RuntimeError('Hardware library differs from reviewed build')
    config = staging / 'real_unconfigured.yaml'
    parameters = yaml.safe_load(config.read_text())['controller_manager']['ros__parameters']
    tree = ET.fromstring(parameters['robot_description'])
    names = [c.attrib['name'] for c in tree.findall('ros2_control')]
    expected_names = [c['name'] for c in manifest['components']]
    if names != expected_names or parameters['hardware_components_initial_state'] != {'unconfigured': names}:
        raise RuntimeError('Every reviewed component must start unconfigured')
    if any(h.findtext('plugin') != 'openarm_hardware/OpenArm_v10HW' for h in tree.findall('ros2_control/hardware')):
        raise RuntimeError('Unexpected hardware plugin')
    for process in Path('/proc').glob('[0-9]*/maps'):
        try:
            if 'libopenarm_hardware.so' in process.read_text():
                raise RuntimeError('An OpenArm hardware process already exists')
        except (FileNotFoundError, PermissionError, ProcessLookupError):
            pass
    # No spawners, lifecycle transitions, or robot command publishers.
    return LaunchDescription([Node(package='controller_manager', executable='ros2_control_node',
                                   parameters=[str(config)], output='screen')])
