"""Seal one isolated J6Kp20 build; never deploy, launch or send commands."""
import copy
import hashlib
import json
from pathlib import Path
import shutil

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT/'generated/stage3_gravity_j4_kp5808_20261027'
TARGET = ROOT/'generated/stage3_gravity_j6_kp20_20261027'


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    old = json.loads((BASE/'staging/manifest.json').read_text())
    for row in old['source_files']:
        assert sha(BASE/row['path']) == row['sha256']
    assert sha(Path(old['gravity_model'])) == old['gravity_model_sha256']
    baseline = {p.relative_to(BASE) for p in (BASE/'src').rglob('*') if p.is_file()}
    candidate = {p.relative_to(TARGET) for p in (TARGET/'src').rglob('*') if p.is_file()}
    assert baseline == candidate
    changed, files = [], []
    for rel in sorted(baseline):
        original, modified = BASE/rel, TARGET/rel
        if sha(original) != sha(modified):
            changed.append(str(rel))
            assert modified.read_text() == original.read_text().replace(
                '13.2, 14.52, 13.2, 4};', '13.2, 20.0, 13.2, 4};', 1)
        files.append({'path': str(rel), 'sha256': sha(modified)})
    assert changed == ['src/openarm_hardware/include/openarm_hardware/v10_simple_hardware.hpp']
    library = TARGET/'install/openarm_hardware/lib/libopenarm_hardware.so'
    link = (TARGET/'build/openarm_hardware/CMakeFiles/openarm_hardware.dir/link.txt').read_text()
    assert str(TARGET/'install/openarm_can/lib/libopenarm_can.a') in link
    assert str(BASE/'install/openarm_can') not in link
    output = TARGET/'staging'
    output.mkdir(exist_ok=False)
    for name, digest in old['configs'].items():
        assert sha(BASE/'staging'/name) == digest
        shutil.copy2(BASE/'staging'/name, output/name)
        assert sha(output/name) == digest
    manifest = copy.deepcopy(old)
    manifest.update(workspace=str(TARGET), baseline_workspace=str(BASE),
                    library=str(library), library_sha256=sha(library), source_files=files,
                    modified_baseline_files=changed,
                    gain_change={'joint': 6, 'kp_before': 14.52, 'kp_after': 20.,
                                 'kd_before_after': .7, 'other_joints_unchanged': True},
                    deployment_performed=False, real_motion_authorized_by_build=False)
    manifest['archived_gains']['DEFAULT_KP'][5] = 20.
    (output/'manifest.json').write_text(json.dumps(manifest, indent=2))
    print(json.dumps({k: v for k, v in manifest.items() if k != 'source_files'}, indent=2))


if __name__ == '__main__':
    main()
