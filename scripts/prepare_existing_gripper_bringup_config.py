"""Prepare a right-gripper config for the existing driver; never launch it."""
import hashlib
import json
from pathlib import Path
import xml.etree.ElementTree as ET

import yaml

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / 'generated/stage3_right_j1_kp80_20261029'
OUT = ROOT / 'logs/existing_gripper_bringup_20261029'


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    manifest = json.loads((BASE / 'staging/manifest.json').read_text())
    library = Path(manifest['library'])
    assert sha(library) == manifest['library_sha256']
    for row in manifest['source_files']:
        assert sha(BASE / row['path']) == row['sha256']
    source = BASE / 'staging/gravity_on_unconfigured.yaml'
    assert sha(source) == manifest['configs'][source.name]
    config = yaml.safe_load(source.read_text())
    params = config['controller_manager']['ros__parameters']
    model = ET.fromstring(params['robot_description'])
    right = next(x for x in model.findall('ros2_control') if x.get('name') == 'openarm_right_hardware_interface')
    left = next(x for x in model.findall('ros2_control') if x.get('name') == 'openarm_left_hardware_interface')
    assert right.find("hardware/param[@name='hand']").text == 'false'
    assert left.find("hardware/param[@name='hand']").text == 'false'
    assert right.find("hardware/param[@name='return_to_zero_on_activate']").text == 'false'
    assert model.find("joint[@name='openarm_right_finger_joint1']") is not None
    assert right.find("joint[@name='openarm_right_finger_joint1']") is None
    right.find("hardware/param[@name='hand']").text = 'true'
    finger = ET.SubElement(right, 'joint', {'name': 'openarm_right_finger_joint1'})
    ET.SubElement(finger, 'command_interface', {'name': 'position'})
    for name in ('position', 'velocity', 'effort'):
        interface = ET.SubElement(finger, 'state_interface', {'name': name})
        ET.SubElement(interface, 'param', {'name': 'initial_value'}).text = '0.0'
    params['robot_description'] = ET.tostring(model, encoding='unicode')
    assert set(params['hardware_components_initial_state']['unconfigured']) == {
        'openarm_left_hardware_interface', 'openarm_right_hardware_interface'}
    OUT.mkdir(exist_ok=False)
    path = OUT / 'right_hand_unconfigured.yaml'
    path.write_text(yaml.safe_dump(config, sort_keys=False))
    report = {'library': str(library), 'library_sha256': sha(library),
              'config': str(path), 'config_sha256': sha(path),
              'source_config': str(source), 'source_sha256': sha(source),
              'right_hand': True, 'left_hand': False, 'automatic_zero': False,
              'components_initially_unconfigured': True, 'controller_auto_spawn': False,
              'limitations': 'Existing driver forces gripper startup joint target to zero, which may move the gripper. No hardware activation or motor command was sent.'}
    (OUT / 'manifest.json').write_text(json.dumps(report, indent=2))
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()
