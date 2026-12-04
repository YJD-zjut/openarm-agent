import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT/'generated/stage3_gravity_j4_kp5808_20261027'
TARGET = ROOT/'generated/stage3_gravity_j6_kp20_20261027'


def test_only_j6_kp_literal_changed_and_no_extra_sources():
    original = {p.relative_to(BASE) for p in (BASE/'src').rglob('*') if p.is_file()}
    candidate = {p.relative_to(TARGET) for p in (TARGET/'src').rglob('*') if p.is_file()}
    assert original == candidate
    changed = []
    for rel in original:
        a, b = BASE/rel, TARGET/rel
        if a.read_bytes() != b.read_bytes():
            changed.append(str(rel))
            assert b.read_text() == a.read_text().replace(
                '13.2, 14.52, 13.2, 4};', '13.2, 20.0, 13.2, 4};', 1)
    assert changed == ['src/openarm_hardware/include/openarm_hardware/v10_simple_hardware.hpp']


def test_manifest_hashes_and_build_not_deployment_authority():
    m = json.loads((TARGET/'staging/manifest.json').read_text())
    assert not m['deployment_performed']
    assert not m['real_motion_authorized_by_build']
    assert m['archived_gains']['DEFAULT_KP'] == [66, 66, 60.5, 58.08, 13.2, 20, 13.2]
    assert m['archived_gains']['DEFAULT_KD'] == [2.8, 2.6, 2, 1.8, .8, .7, .6]
    assert hashlib.sha256(Path(m['library']).read_bytes()).hexdigest() == m['library_sha256']
    for row in m['source_files']:
        assert hashlib.sha256((TARGET/row['path']).read_bytes()).hexdigest() == row['sha256']


def test_configs_and_gravity_model_unchanged():
    m = json.loads((TARGET/'staging/manifest.json').read_text())
    old = json.loads((BASE/'staging/manifest.json').read_text())
    for name, digest in m['configs'].items():
        assert (TARGET/'staging'/name).read_bytes() == (BASE/'staging'/name).read_bytes()
        assert hashlib.sha256((TARGET/'staging'/name).read_bytes()).hexdigest() == digest
    assert m['gravity_model'] == old['gravity_model']
    assert hashlib.sha256(Path(m['gravity_model']).read_bytes()).hexdigest() == old['gravity_model_sha256']


def test_own_sdk_link_and_byte_identical_sdk_sources():
    link = (TARGET/'build/openarm_hardware/CMakeFiles/openarm_hardware.dir/link.txt').read_text()
    assert str(TARGET/'install/openarm_can/lib/libopenarm_can.a') in link
    assert str(BASE/'install/openarm_can') not in link
    for p in (BASE/'src/openarm_can').rglob('*'):
        if p.is_file():
            assert p.read_bytes() == (TARGET/p.relative_to(BASE)).read_bytes()


def test_installed_gain_header_is_candidate_source():
    relative = Path('include/openarm_hardware/v10_simple_hardware.hpp')
    assert (TARGET/'install/openarm_hardware'/relative).read_bytes() == (
        TARGET/'src/openarm_hardware'/relative).read_bytes()
