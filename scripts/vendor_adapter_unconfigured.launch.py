"""Reviewed adapter staging only: no lifecycle transitions or controllers."""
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
    workspace = root / 'generated/vendor_startup_adapter_20261023'
    staging = root / 'generated/vendor_adapter_staging_20261023_guarded'
    manifest = json.loads((staging / 'manifest.json').read_text())
    expected = workspace / 'install/openarm_hardware'
    if Path(get_package_prefix('openarm_hardware')).resolve() != expected.resolve():
        raise RuntimeError('Wrong overlay: expected the reviewed startup adapter')
    config = staging / 'real_unconfigured.yaml'
    for path, checksum in [(Path(manifest['library']), manifest['library_sha256']),
                           (config, manifest['config_sha256'])]:
        if hashlib.sha256(path.read_bytes()).hexdigest() != checksum:
            raise RuntimeError('Reviewed artifact changed: ' + str(path))
    for path, checksum in manifest['source_hashes'].items():
        if hashlib.sha256((workspace / path).read_bytes()).hexdigest() != checksum:
            raise RuntimeError('Adapter sources changed since review: ' + path)
    params = yaml.safe_load(config.read_text())['controller_manager']['ros__parameters']
    tree = ET.fromstring(params['robot_description'])
    names = [c.attrib['name'] for c in tree.findall('ros2_control')]
    if names != [c['name'] for c in manifest['components']] or params['hardware_components_initial_state'] != {'unconfigured': names}:
        raise RuntimeError('Both reviewed components must remain unconfigured')
    if any(h.findtext('plugin') != 'openarm_hardware/OpenArm_v10HW' for h in tree.findall('ros2_control/hardware')):
        raise RuntimeError('Unexpected hardware plugin')
    for process in Path('/proc').glob('[0-9]*/maps'):
        try:
            if 'libopenarm_hardware.so' in process.read_text():
                raise RuntimeError('An OpenArm hardware process already exists')
        except (FileNotFoundError, PermissionError, ProcessLookupError):
            pass
    return LaunchDescription([Node(package='controller_manager', executable='ros2_control_node',
                                   parameters=[str(config)], output='screen')])
