#!/usr/bin/env python3
"""Bind the tested startup adapter to a separate unconfigured deployment."""
import hashlib
import json
from pathlib import Path
import yaml


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    root = Path(__file__).resolve().parents[1]
    ws = root / 'generated/vendor_startup_adapter_20261023'
    original = root / 'generated/vendor_new_source_20261022'
    base = root / 'generated/vendor_staging_20261023'
    output = root / 'generated/vendor_adapter_staging_20261023_guarded'
    verification = json.loads((ws / 'VERIFICATION_INACTIVE_GUARD.json').read_text())
    library = ws / 'install/openarm_hardware/lib/libopenarm_hardware.so'
    assert sha(library) == verification['library_sha256']
    pristine_manifest = json.loads((original / 'SOURCE_MANIFEST.json').read_text())
    assert all(sha(original / row['path']) == row['sha256'] for row in pristine_manifest['files'])
    relative_config = Path('install/openarm_bringup/share/openarm_bringup/config/v10_controllers/openarm_v10_bimanual_controllers.yaml')
    assert (ws / relative_config).read_bytes() == (original / relative_config).read_bytes()
    header = Path('src/openarm_hardware/include/openarm_hardware/v10_simple_hardware.hpp')
    assert (ws / header).read_text().replace('  bool startup_target_ready_ = false;\n', '') == (original / header).read_text()
    cache = (ws / 'build/openarm_hardware/CMakeCache.txt').read_text()
    assert 'OpenArmCAN_DIR:PATH=' + str(ws / 'install/openarm_can/lib/cmake/OpenArmCAN') in cache
    config = yaml.safe_load((base / 'real_unconfigured.yaml').read_text())
    manifest = json.loads((base / 'manifest.json').read_text())
    manifest.update(library=str(library), library_sha256=sha(library),
                    source_controller_config=str(ws / relative_config),
                    variant='vendor_new_with_feedback_startup_adapter',
                    gains_unchanged=True, encoding_profile_unchanged=True,
                    activation_authorized=False)
    output.mkdir(exist_ok=False)
    path = output / 'real_unconfigured.yaml'
    path.write_text(yaml.safe_dump(config))
    manifest['config_sha256'] = sha(path)
    manifest['source_hashes'] = {str(p.relative_to(ws)): sha(p) for p in (ws / 'src').rglob('*') if p.is_file()}
    (output / 'manifest.json').write_text(json.dumps(manifest, indent=2))
    print(json.dumps({'output': str(output), 'library': str(library),
                      'gains_unchanged': True, 'encoding_profile_unchanged': True,
                      'activation_authorized': False}, indent=2))


if __name__ == '__main__':
    main()
