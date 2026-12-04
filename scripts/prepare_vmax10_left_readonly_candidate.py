"""Seal an offline right-arm encoding candidate without loading hardware."""
import copy
import hashlib
import json
from pathlib import Path
import shutil

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / 'generated/stage3_right_vmax10_20261029'
TARGET = ROOT / 'generated/stage3_vmax10_left_readonly_20261029'


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    old = json.loads((BASE / 'staging/manifest.json').read_text())
    for row in old['source_files']:
        assert sha(BASE / row['path']) == row['sha256']
    assert sha(Path(old['library'])) == old['library_sha256']
    assert sha(Path(old['gravity_model'])) == old['gravity_model_sha256']
    baseline = {p.relative_to(BASE) for p in (BASE / 'src').rglob('*') if p.is_file()}
    candidate = {p.relative_to(TARGET) for p in (TARGET / 'src').rglob('*') if p.is_file()}
    assert baseline == candidate
    changed = [str(p) for p in sorted(baseline) if sha(BASE / p) != sha(TARGET / p)]
    assert changed == ['src/openarm_hardware/src/v10_simple_hardware.cpp']
    original = (BASE / changed[0]).read_text()
    replacement = '''hardware_interface::return_type OpenArm_v10HW::write(
    const rclcpp::Time& /*time*/, const rclcpp::Duration& /*period*/) {
  if (arm_prefix_ == "left_" && get_state().label() != "active") {
    return hardware_interface::return_type::OK;
  }'''
    assert (TARGET / changed[0]).read_text() == original.replace(
        'hardware_interface::return_type OpenArm_v10HW::write(\n    const rclcpp::Time& /*time*/, const rclcpp::Duration& /*period*/) {', replacement, 1)
    link = (TARGET / 'build/openarm_hardware/CMakeFiles/openarm_hardware.dir/link.txt').read_text()
    assert str(TARGET / 'install/openarm_can/lib/libopenarm_can.a') in link
    output = TARGET / 'staging'
    output.mkdir(exist_ok=False)
    for name, digest in old['configs'].items():
        assert sha(BASE / 'staging' / name) == digest
        shutil.copy2(BASE / 'staging' / name, output / name)
        assert sha(output / name) == digest
    library = TARGET / 'install/openarm_hardware/lib/libopenarm_hardware.so'
    manifest = copy.deepcopy(old)
    manifest.update(workspace=str(TARGET), baseline_workspace=str(BASE), library=str(library),
                    library_sha256=sha(library),
                    source_files=[{'path': str(p), 'sha256': sha(TARGET / p)} for p in sorted(candidate)],
                    modified_baseline_files=changed, deployment_performed=False,
                    real_motion_authorized_by_build=False)
    (output / 'manifest.json').write_text(json.dumps(manifest, indent=2))
    print('Candidate sealed:', manifest['library_sha256'])


if __name__ == '__main__':
    main()
