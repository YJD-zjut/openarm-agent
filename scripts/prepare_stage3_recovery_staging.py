#!/usr/bin/env python3
"""Bind archived task control to the current geometry, unconfigured and arm-only."""
import hashlib
import json
from pathlib import Path
import xml.etree.ElementTree as ET
import yaml


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    root = Path(__file__).resolve().parents[1]
    workspace = root / 'generated/stage3_recovery_20261023'
    output = workspace / 'staging'
    audit = json.loads((workspace / 'AUDIT.json').read_text())
    build = json.loads((workspace / 'BUILD_VERIFICATION.json').read_text())
    for row in audit['source_files']:
        assert sha(workspace / row['path']) == row['sha256']
    library = Path(build['hardware_library'])
    assert sha(library) == build['hardware_library_sha256']
    base = root / 'generated/vendor_adapter_staging_20261023_guarded/real_unconfigured.yaml'
    tree = ET.fromstring(yaml.safe_load(base.read_text())['controller_manager']['ros__parameters']['robot_description'])
    geometry = [ET.tostring(x) for x in tree if x.tag != 'ros2_control']
    components = []
    for component in tree.findall('ros2_control'):
        hardware = component.find('hardware')
        assert hardware.findtext('plugin') == 'openarm_hardware/OpenArm_v10HW'
        params = {p.attrib['name']: p for p in hardware.findall('param')}
        prefix = params['arm_prefix'].text
        assert (prefix, params['can_interface'].text) in [('right_', 'can0'), ('left_', 'can1')]
        params['hand'].text = 'false'
        startup = ET.SubElement(hardware, 'param', name='return_to_zero_on_activate')
        startup.text = 'false'
        for joint in list(component.findall('joint')):
            if joint.attrib['name'] == f'openarm_{prefix}finger_joint1':
                component.remove(joint)
        joints = [j.attrib['name'] for j in component.findall('joint')]
        assert joints == [f'openarm_{prefix}joint{i}' for i in range(1, 8)]
        components.append({'name': component.attrib['name'], 'can': params['can_interface'].text, 'joints': joints})
    assert geometry == [ET.tostring(x) for x in tree if x.tag != 'ros2_control']
    archived_config = workspace / 'install/openarm_bringup/share/openarm_bringup/config/v10_controllers/openarm_v10_bimanual_controllers.yaml'
    config = yaml.safe_load(archived_config.read_text())
    config['controller_manager']['ros__parameters'].update(
        robot_description=ET.tostring(tree, encoding='unicode'),
        hardware_components_initial_state={'unconfigured': [c['name'] for c in components]})
    output.mkdir(exist_ok=False)
    target = output / 'real_unconfigured.yaml'
    target.write_text(yaml.safe_dump(config))
    manifest = {'library': str(library), 'library_sha256': sha(library), 'config_sha256': sha(target),
                'components': components, 'workspace': str(workspace),
                'source_files': audit['source_files'], 'physical_geometry_unchanged': True,
                'archived_gains': audit['gains_archived_candidate'],
                'commissioning_grippers_disabled': True, 'return_to_zero_on_activate': False,
                'archived_controller_config': str(archived_config),
                'hardware_source_modified': False, 'deployment_performed': False}
    (output / 'manifest.json').write_text(json.dumps(manifest, indent=2))
    print(json.dumps({k:v for k,v in manifest.items() if k != 'source_files'}, indent=2))


if __name__ == '__main__':
    main()
