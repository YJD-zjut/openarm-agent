"""Cold-load the recovered task control; no activation, spawners or motion."""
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
    workspace = root / 'generated/stage3_recovery_20261023'
    manifest = json.loads((workspace / 'staging/manifest.json').read_text())
    if Path(get_package_prefix('openarm_hardware')).resolve() != workspace / 'install/openarm_hardware':
        raise RuntimeError('Expected the recovered Stage 3 overlay')
    config = workspace / 'staging/real_unconfigured.yaml'
    for path, digest in [(Path(manifest['library']), manifest['library_sha256']),
                         (config, manifest['config_sha256'])]:
        if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
            raise RuntimeError('Recovered artifact changed: ' + str(path))
    for row in manifest['source_files']:
        if hashlib.sha256((workspace / row['path']).read_bytes()).hexdigest() != row['sha256']:
            raise RuntimeError('Archived source was modified: ' + row['path'])
    params = yaml.safe_load(config.read_text())['controller_manager']['ros__parameters']
    tree = ET.fromstring(params['robot_description'])
    names = [c.attrib['name'] for c in tree.findall('ros2_control')]
    if names != [c['name'] for c in manifest['components']] or params['hardware_components_initial_state'] != {'unconfigured': names}:
        raise RuntimeError('Both arms must remain unconfigured')
    for hardware in tree.findall('ros2_control/hardware'):
        values = {p.attrib['name']: p.text for p in hardware.findall('param')}
        if hardware.findtext('plugin') != 'openarm_hardware/OpenArm_v10HW' or values.get('hand') != 'false' or values.get('return_to_zero_on_activate') != 'false':
            raise RuntimeError('Unexpected plugin, gripper activation or startup zero')
    for process in Path('/proc').glob('[0-9]*/maps'):
        try:
            if 'libopenarm_hardware.so' in process.read_text():
                raise RuntimeError('Stop the existing hardware process through the reviewed cold handover first')
        except (FileNotFoundError, PermissionError, ProcessLookupError):
            pass
    return LaunchDescription([Node(package='controller_manager', executable='ros2_control_node',
                                   parameters=[str(config)], output='screen')])
