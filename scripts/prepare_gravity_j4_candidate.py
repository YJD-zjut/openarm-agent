"""Seal the isolated J4+10% candidate; no ROS, CAN or runtime deployment."""
import copy
import hashlib
import json
from pathlib import Path
import shutil

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / 'generated/stage3_gravity_only_20261027'
TARGET = ROOT / 'generated/stage3_gravity_j4_kp5808_20261027'


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    old = json.loads((BASE / 'staging/manifest.json').read_text())
    for row in old['source_files']:
        assert sha(BASE / row['path']) == row['sha256']
    changed, files = [], []
    for original in sorted((BASE / 'src').rglob('*')):
        if not original.is_file():
            continue
        rel = original.relative_to(BASE)
        candidate = TARGET / rel
        if sha(original) != sha(candidate):
            changed.append(str(rel))
            assert candidate.read_text() == original.read_text().replace('60.5, 52.8,', '60.5, 58.08,', 1)
        files.append({'path': str(rel), 'sha256': sha(candidate)})
    assert changed == ['src/openarm_hardware/include/openarm_hardware/v10_simple_hardware.hpp']
    output = TARGET / 'staging'
    output.mkdir(exist_ok=False)
    for name in old['configs']:
        shutil.copy2(BASE / 'staging' / name, output / name)
        assert sha(output / name) == old['configs'][name]
    manifest = copy.deepcopy(old)
    library = TARGET / 'install/openarm_hardware/lib/libopenarm_hardware.so'
    manifest.update(workspace=str(TARGET), baseline_workspace=str(BASE),
                    library=str(library), library_sha256=sha(library),
                    source_files=files, modified_baseline_files=changed,
                    gain_change={'joint': 4, 'kp_before': 52.8, 'kp_after': 58.08,
                                 'kd_before_after': 1.8, 'other_joints_unchanged': True},
                    deployment_performed=False, real_motion_authorized_by_build=False)
    manifest['archived_gains']['DEFAULT_KP'][3] = 58.08
    (output / 'manifest.json').write_text(json.dumps(manifest, indent=2))
    print(json.dumps({k: v for k, v in manifest.items() if k != 'source_files'}, indent=2))


if __name__ == '__main__':
    main()
