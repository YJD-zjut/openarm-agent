#!/usr/bin/env python3
"""Generate inactive staging files offline, preserving all robot geometry."""
import copy
import hashlib
import json
from pathlib import Path
import xml.etree.ElementTree as ET
import yaml


def main():
    root = Path(__file__).resolve().parents[1]
    ws = root / 'generated/vendor_new_source_20261022'
    out = root / 'generated/vendor_staging_20261023'
    archived = root / 'logs/control_provenance_20261022_01/runtime_launch_params.yaml'
    tree = ET.fromstring(yaml.safe_load(archived.read_text())['/**']['ros__parameters']['robot_description'])
    geometry = [ET.tostring(c) for c in tree if c.tag != 'ros2_control']
    components = []
    removed = []
    for c in tree.findall('ros2_control'):
        h = c.find('hardware')
        assert h.findtext('plugin') == 'openarm_hardware/OpenArm_v10HW'
        params = {p.attrib['name']: p.text for p in h.findall('param')}
        prefix = params['arm_prefix']
        assert (prefix, params['can_interface']) in [('left_', 'can1'), ('right_', 'can0')]
        expected = [f'openarm_{prefix}joint{i}' for i in range(1, 8)] + [f'openarm_{prefix}finger_joint1']
        assert [j.attrib['name'] for j in c.findall('joint')] == expected
        for p in list(h.findall('param')):
            if p.attrib['name'] not in {'arm_prefix', 'can_interface', 'hand', 'can_fd'}:
                removed.append([c.attrib['name'], p.attrib['name']])
                h.remove(p)
        for joint in c.findall('joint'):
            for interface in list(joint.findall('command_interface')):
                if interface.attrib['name'] == 'impedance_mode':
                    joint.remove(interface)
                else:
                    assert interface.attrib['name'] in {'position', 'velocity', 'effort'}
        components.append({'name': c.attrib['name'], 'can': params['can_interface'], 'joints': expected})
    assert len(components) == 2
    assert geometry == [ET.tostring(c) for c in tree if c.tag != 'ros2_control']
    config_path = ws / 'install/openarm_bringup/share/openarm_bringup/config/v10_controllers/openarm_v10_bimanual_controllers.yaml'
    config = yaml.safe_load(config_path.read_text())
    parameters = config['controller_manager']['ros__parameters']
    parameters['hardware_components_initial_state'] = {'unconfigured': [c['name'] for c in components]}
    parameters['robot_description'] = ET.tostring(tree, encoding='unicode')
    mock = copy.deepcopy(config)
    for h in tree.findall('ros2_control/hardware'):
        h.clear()
        ET.SubElement(h, 'plugin').text = 'mock_components/GenericSystem'
    mock['controller_manager']['ros__parameters']['robot_description'] = ET.tostring(tree, encoding='unicode')
    out.mkdir(exist_ok=False)
    (out / 'real_unconfigured.yaml').write_text(yaml.safe_dump(config))
    (out / 'mock_unconfigured.yaml').write_text(yaml.safe_dump(mock))
    library = ws / 'install/openarm_hardware/lib/libopenarm_hardware.so'
    evidence = {'components': components, 'geometry_unchanged': True,
                'removed_unsupported_parameters': removed,
                'library': str(library), 'library_sha256': hashlib.sha256(library.read_bytes()).hexdigest(),
                'source_controller_config': str(config_path), 'hardware_started': False,
                'activation_policy': 'Unconfigured only; no spawner, configure, activate, or target publication.'}
    (out / 'manifest.json').write_text(json.dumps(evidence, indent=2))
    print(json.dumps(evidence, indent=2))


if __name__ == '__main__':
    main()
