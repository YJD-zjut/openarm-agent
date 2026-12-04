"""Seal a cold-start candidate; no ROS, CAN or motor commands."""
import copy
import hashlib
import json
from pathlib import Path
import xml.etree.ElementTree as ET

import yaml

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / 'generated/stage3_right_j1_kp80_20261029'
TARGET = ROOT / 'generated/stage3_gripper_hold_actual_20261029'


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    old = json.loads((BASE / 'staging/manifest.json').read_text())
    assert sha(Path(old['library'])) == old['library_sha256']
    for row in old['source_files']:
        assert sha(BASE / row['path']) == row['sha256']
    original = {p.relative_to(BASE) for p in (BASE / 'src').rglob('*') if p.is_file()}
    changed = {p.relative_to(TARGET) for p in (TARGET / 'src').rglob('*') if p.is_file()}
    assert original == changed
    diff = [p for p in sorted(original) if sha(BASE / p) != sha(TARGET / p)]
    assert diff == [Path('src/openarm_hardware/src/v10_simple_hardware.cpp')]
    before = (BASE / diff[0]).read_text()
    after = before.replace('  gripper_startup_command_ = GRIPPER_STARTUP_POSITION;',
                           '  gripper_startup_command_ = hand_ ? pos_states_[ARM_DOF] : GRIPPER_STARTUP_POSITION;', 1)
    after = after.replace('    // Keep the gripper at the configured startup pose until a *different* gripper target arrives.',
                          '    // Hold the measured activation position until a different target arrives.', 1)
    after = after.replace('        pos_commands_[ARM_DOF] = GRIPPER_STARTUP_POSITION;\n        commanded_joint = GRIPPER_STARTUP_POSITION;',
                          '        pos_commands_[ARM_DOF] = gripper_startup_command_;\n        commanded_joint = gripper_startup_command_;', 1)
    after = after.replace('        commanded_joint = GRIPPER_STARTUP_POSITION;\n        pos_commands_[ARM_DOF] = GRIPPER_STARTUP_POSITION;',
                          '        commanded_joint = gripper_startup_command_;\n        pos_commands_[ARM_DOF] = gripper_startup_command_;', 1)
    assert (TARGET / diff[0]).read_text() == after
    config_file = BASE / 'staging/gravity_on_unconfigured.yaml'
    assert sha(config_file) == old['configs'][config_file.name]
    config = yaml.safe_load(config_file.read_text())
    params = config['controller_manager']['ros__parameters']
    model = ET.fromstring(params['robot_description'])
    right = next(c for c in model.findall('ros2_control') if c.get('name') == 'openarm_right_hardware_interface')
    left = next(c for c in model.findall('ros2_control') if c.get('name') == 'openarm_left_hardware_interface')
    assert right.find("hardware/param[@name='hand']").text == 'false'
    assert left.find("hardware/param[@name='hand']").text == 'false'
    assert right.find("hardware/param[@name='return_to_zero_on_activate']").text == 'false'
    assert model.find("joint[@name='openarm_right_finger_joint1']") is not None
    right.find("hardware/param[@name='hand']").text = 'true'
    assert right.find("joint[@name='openarm_right_finger_joint1']") is None
    joint = ET.SubElement(right, 'joint', {'name': 'openarm_right_finger_joint1'})
    ET.SubElement(joint, 'command_interface', {'name': 'position'})
    for name in ('position', 'velocity', 'effort'):
        interface = ET.SubElement(joint, 'state_interface', {'name': name})
        ET.SubElement(interface, 'param', {'name': 'initial_value'}).text = '0.0'
    params['robot_description'] = ET.tostring(model, encoding='unicode')
    assert set(params['hardware_components_initial_state']['unconfigured']) == {
        'openarm_left_hardware_interface', 'openarm_right_hardware_interface'}
    library = TARGET / 'install/openarm_hardware/lib/libopenarm_hardware.so'
    link = (TARGET / 'build/openarm_hardware/CMakeFiles/openarm_hardware.dir/link.txt').read_text()
    assert str(TARGET / 'install/openarm_can/lib/libopenarm_can.a') in link
    output = TARGET / 'staging'
    output.mkdir(exist_ok=False)
    config_out = output / 'gravity_on_unconfigured.yaml'
    config_out.write_text(yaml.safe_dump(config, sort_keys=False))
    manifest = copy.deepcopy(old)
    manifest.update(workspace=str(TARGET), baseline_workspace=str(BASE), library=str(library),
                    library_sha256=sha(library), configs={config_out.name: sha(config_out)},
                    source_files=[{'path': str(p), 'sha256': sha(TARGET / p)} for p in sorted(changed)],
                    modified_baseline_files=[str(x) for x in diff], deployment_performed=False,
                    real_motion_authorized_by_build=False)
    (output / 'manifest.json').write_text(json.dumps(manifest, indent=2))
    print('Candidate sealed:', manifest['library_sha256'])


if __name__ == '__main__':
    main()
