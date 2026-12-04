"""Write isolated, unconfigured gravity A/B artifacts; no ROS or CAN access."""
import hashlib
import json
from pathlib import Path
import xml.etree.ElementTree as ET

import yaml

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / 'generated/stage3_kp_j6_1452_20261026'
CANDIDATE = ROOT / 'generated/stage3_gravity_only_20261027'


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    old = json.loads((BASE / 'staging/manifest.json').read_text())
    assert sha(Path(old['library'])) == old['library_sha256']
    changed = []
    files = []
    for source in sorted((BASE / 'src').rglob('*')):
        if not source.is_file():
            continue
        relative = source.relative_to(BASE)
        target = CANDIDATE / relative
        if sha(source) != sha(target):
            changed.append(str(relative))
        files.append({'path': str(relative), 'sha256': sha(target)})
    expected = {'src/openarm_hardware/' + p for p in
                ['CMakeLists.txt', 'package.xml', 'src/v10_simple_hardware.cpp',
                 'include/openarm_hardware/v10_simple_hardware.hpp']}
    assert set(changed) == expected, changed
    base_header = (BASE / 'src/openarm_hardware/include/openarm_hardware/v10_simple_hardware.hpp').read_text()
    header = (CANDIDATE / 'src/openarm_hardware/include/openarm_hardware/v10_simple_hardware.hpp').read_text()
    for name in ('DEFAULT_KP', 'DEFAULT_KD', 'DEFAULT_MOTOR_TYPES'):
        a = base_header.split(name + ' = ', 1)[1].split(';', 1)[0]
        b = header.split(name + ' = ', 1)[1].split(';', 1)[0]
        assert a == b
    cpp = (CANDIDATE / 'src/openarm_hardware/src/v10_simple_hardware.cpp').read_text()
    assert 'position_integral_' not in cpp and 'impedance_mode' not in cpp
    for file in (CANDIDATE / 'src').rglob('*'):
        if file.is_file() and not (BASE / file.relative_to(CANDIDATE)).exists():
            files.append({'path': str(file.relative_to(CANDIDATE)), 'sha256': sha(file)})
    output = CANDIDATE / 'staging'
    output.mkdir(exist_ok=False)
    original = yaml.safe_load((BASE / 'staging/real_unconfigured.yaml').read_text())
    tree = ET.fromstring(original['controller_manager']['ros__parameters']['robot_description'])
    geometry = [ET.tostring(x) for x in tree if x.tag != 'ros2_control']
    model = ROOT / 'generated/v10_bimanual_stock_gravity.urdf'
    config_hashes = {}
    for enabled, filename in [(False, 'baseline_off_unconfigured.yaml'), (True, 'gravity_on_unconfigured.yaml')]:
        config = yaml.safe_load((BASE / 'staging/real_unconfigured.yaml').read_text())
        current = ET.fromstring(config['controller_manager']['ros__parameters']['robot_description'])
        for component in current.findall('ros2_control'):
            hardware = component.find('hardware')
            params = {p.get('name'): p.text for p in hardware.findall('param')}
            assert params['hand'] == params['return_to_zero_on_activate'] == 'false'
            values = {'gravity_compensation_enabled': 'true' if enabled and params['arm_prefix'] == 'right_' else 'false',
                      'gravity_compensation_urdf_path': str(model),
                      'gravity_compensation_scale': '0.75', 'gravity_compensation_ramp_seconds': '2.0'}
            for key, value in values.items():
                assert key not in params
                ET.SubElement(hardware, 'param', name=key).text = value
        assert geometry == [ET.tostring(x) for x in current if x.tag != 'ros2_control']
        config['controller_manager']['ros__parameters']['robot_description'] = ET.tostring(current, encoding='unicode')
        assert config['controller_manager']['ros__parameters']['hardware_components_initial_state'] == original['controller_manager']['ros__parameters']['hardware_components_initial_state']
        target = output / filename
        target.write_text(yaml.safe_dump(config))
        config_hashes[filename] = sha(target)
    library = CANDIDATE / 'install/openarm_hardware/lib/libopenarm_hardware.so'
    manifest = {'workspace': str(CANDIDATE), 'baseline_workspace': str(BASE),
                'library': str(library), 'library_sha256': sha(library),
                'configs': config_hashes, 'gravity_model': str(model), 'gravity_model_sha256': sha(model),
                'archived_gains': old['archived_gains'], 'components': old['components'],
                'source_files': files, 'modified_baseline_files': changed,
                'integral_present': False, 'sdk_source_unchanged': True,
                'physical_geometry_unchanged': True, 'deployment_performed': False,
                'real_motion_authorized_by_build': False}
    (output / 'manifest.json').write_text(json.dumps(manifest, indent=2))
    print(json.dumps({k: v for k, v in manifest.items() if k != 'source_files'}, indent=2))


if __name__ == '__main__':
    main()
