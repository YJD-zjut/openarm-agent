import hashlib
import json
from pathlib import Path
import xml.etree.ElementTree as ET

import yaml

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / 'generated/stage3_kp_j6_1452_20261026'
CANDIDATE = ROOT / 'generated/stage3_gravity_only_20261027'


def load_config(name):
    return yaml.safe_load((CANDIDATE / 'staging' / name).read_text())


def test_manifest_matches_built_library_and_sources():
    m = json.loads((CANDIDATE / 'staging/manifest.json').read_text())
    assert not m['deployment_performed']
    assert hashlib.sha256(Path(m['library']).read_bytes()).hexdigest() == m['library_sha256']
    for row in m['source_files']:
        assert hashlib.sha256((CANDIDATE / row['path']).read_bytes()).hexdigest() == row['sha256']


def test_sdk_source_is_byte_identical():
    for p in (BASE / 'src/openarm_can').rglob('*'):
        if p.is_file():
            assert p.read_bytes() == (CANDIDATE / p.relative_to(BASE)).read_bytes()


def test_ab_configs_differ_only_by_right_gravity_flag():
    a = load_config('baseline_off_unconfigured.yaml')
    b = load_config('gravity_on_unconfigured.yaml')
    ar = ET.fromstring(a['controller_manager']['ros__parameters'].pop('robot_description'))
    br = ET.fromstring(b['controller_manager']['ros__parameters'].pop('robot_description'))
    assert a == b
    differences = []
    for ac, bc in zip(ar.findall('ros2_control'), br.findall('ros2_control')):
        for ap, bp in zip(ac.findall('hardware/param'), bc.findall('hardware/param')):
            if ap.text != bp.text:
                differences.append((ac.get('name'), ap.get('name'), ap.text, bp.text))
                bp.text = ap.text
    assert differences == [('openarm_right_hardware_interface', 'gravity_compensation_enabled', 'false', 'true')]
    assert ET.tostring(ar) == ET.tostring(br)


def test_unconfigured_grippers_and_startup_retained():
    cfg = load_config('gravity_on_unconfigured.yaml')['controller_manager']['ros__parameters']
    tree = ET.fromstring(cfg['robot_description'])
    assert len(cfg['hardware_components_initial_state']['unconfigured']) == 2
    for c in tree.findall('ros2_control'):
        params = {p.get('name'): p.text for p in c.findall('hardware/param')}
        assert params['hand'] == params['return_to_zero_on_activate'] == 'false'


def test_geometry_unchanged_and_no_integral():
    old = yaml.safe_load((BASE / 'staging/real_unconfigured.yaml').read_text())
    new = load_config('gravity_on_unconfigured.yaml')
    trees = [ET.fromstring(x['controller_manager']['ros__parameters']['robot_description']) for x in (old, new)]
    assert [ET.tostring(c) for c in trees[0] if c.tag != 'ros2_control'] == [ET.tostring(c) for c in trees[1] if c.tag != 'ros2_control']
    cpp = (CANDIDATE / 'src/openarm_hardware/src/v10_simple_hardware.cpp').read_text()
    assert 'position_integral_' not in cpp
    assert cpp.index('gravity_feedforward_.initialize') < cpp.index('std::make_unique<openarm::can::socket::OpenArm>')


def test_candidate_links_own_sdk_static_archive():
    link = (CANDIDATE / 'build/openarm_hardware/CMakeFiles/openarm_hardware.dir/link.txt').read_text()
    assert str(CANDIDATE / 'install/openarm_can/lib/libopenarm_can.a') in link
    assert str(BASE / 'install/openarm_can') not in link
