import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / 'generated/stage3_gravity_only_20261027'
TARGET = ROOT / 'generated/stage3_gravity_j4_kp5808_20261027'


def test_only_j4_header_literal_changed():
    changes = []
    for p in (BASE / 'src').rglob('*'):
        if not p.is_file():
            continue
        rel = p.relative_to(BASE)
        q = TARGET / rel
        if p.read_bytes() != q.read_bytes():
            changes.append(str(rel))
            assert q.read_text() == p.read_text().replace('60.5, 52.8,', '60.5, 58.08,', 1)
    assert changes == ['src/openarm_hardware/include/openarm_hardware/v10_simple_hardware.hpp']


def test_candidate_manifest_and_all_source_hashes():
    m = json.loads((TARGET / 'staging/manifest.json').read_text())
    assert not m['deployment_performed']
    assert m['archived_gains']['DEFAULT_KP'] == [66, 66, 60.5, 58.08, 13.2, 14.52, 13.2]
    assert m['archived_gains']['DEFAULT_KD'] == [2.8, 2.6, 2, 1.8, .8, .7, .6]
    assert hashlib.sha256(Path(m['library']).read_bytes()).hexdigest() == m['library_sha256']
    for row in m['source_files']:
        assert hashlib.sha256((TARGET / row['path']).read_bytes()).hexdigest() == row['sha256']


def test_configs_identical_to_gravity_baseline():
    m = json.loads((TARGET / 'staging/manifest.json').read_text())
    for name, digest in m['configs'].items():
        assert (TARGET / 'staging' / name).read_bytes() == (BASE / 'staging' / name).read_bytes()
        assert hashlib.sha256((TARGET / 'staging' / name).read_bytes()).hexdigest() == digest


def test_candidate_uses_own_sdk():
    link = (TARGET / 'build/openarm_hardware/CMakeFiles/openarm_hardware.dir/link.txt').read_text()
    assert str(TARGET / 'install/openarm_can/lib/libopenarm_can.a') in link
    assert str(BASE / 'install/openarm_can') not in link
