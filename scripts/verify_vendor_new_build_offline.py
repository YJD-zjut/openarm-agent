#!/usr/bin/env python3
"""Fingerprint the isolated build and compare paths without loading a plugin."""

import hashlib
import json
from pathlib import Path
import subprocess


def digest(path):
    value = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(1048576), b''):
            value.update(block)
    return value.hexdigest()


def main():
    root = Path(__file__).resolve().parents[1]
    workspace = root / 'generated/vendor_new_source_20261022'
    output = workspace / 'BUILD_VERIFICATION.json'
    if output.exists():
        raise RuntimeError('Refusing to overwrite build evidence')
    manifest = json.loads((workspace / 'SOURCE_MANIFEST.json').read_text())
    changed = [row['path'] for row in manifest['files']
               if digest(workspace / row['path']) != row['sha256']]
    if changed:
        raise RuntimeError('Reviewed source changed: ' + str(changed))
    records = []
    for relative in [
        'install/openarm_hardware/lib/libopenarm_hardware.so',
        'install/openarm_can/lib/libopenarm_can.a',
        'install/openarm_bringup/share/openarm_bringup/config/v10_controllers/openarm_v10_bimanual_controllers.yaml',
        'install/openarm_teleop/bin/gravity_comp',
        'install/openarm_teleop/bin/record_grav_comp_trajectory',
        'build/openarm_hardware/CMakeCache.txt',
        'build/openarm_hardware/CMakeFiles/openarm_hardware.dir/link.txt',
        'build/openarm_teleop/CMakeCache.txt',
    ]:
        path = workspace / relative
        records.append({'path': str(path), 'sha256': digest(path), 'bytes': path.stat().st_size})
    sdk = str(workspace / 'install/openarm_can/lib/cmake/OpenArmCAN')
    for package in ['openarm_hardware', 'openarm_teleop']:
        cache = (workspace / 'build' / package / 'CMakeCache.txt').read_text()
        if 'OpenArmCAN_DIR:PATH=' + sdk not in cache:
            raise RuntimeError('Unexpected SDK underlay in ' + package)
    link = (workspace / 'build/openarm_hardware/CMakeFiles/openarm_hardware.dir/link.txt').read_text()
    if str(workspace / 'install/openarm_can/lib/libopenarm_can.a') not in link or 'dynamics.cpp' in link:
        raise RuntimeError('Hardware link does not match reviewed new source')
    runtime = []
    for process in Path('/proc').iterdir():
        if not process.name.isdigit():
            continue
        try:
            if (process / 'comm').read_text().strip() != 'ros2_control_no':
                continue
            paths = sorted({line.split()[-1] for line in (process / 'maps').read_text().splitlines()
                            if 'libopenarm_hardware.so' in line})
            runtime.append({'pid': int(process.name), 'hardware_library_paths': paths})
        except (FileNotFoundError, PermissionError):
            continue
    notes = subprocess.check_output(['readelf', '-n', str(workspace / 'install/openarm_hardware/lib/libopenarm_hardware.so')], text=True)
    result = {'source_files_unchanged': len(manifest['files']), 'artifacts': records,
              'same_workspace_sdk_confirmed': True, 'hardware_has_model_gravity_linkage': False,
              'hardware_elf_notes': notes, 'runtime_observation': runtime,
              'deployment_performed': False, 'motion_sent': False}
    with output.open('x') as stream:
        json.dump(result, stream, indent=2)
    print(json.dumps({key: value for key, value in result.items() if key not in ['artifacts', 'hardware_elf_notes']}, indent=2))


if __name__ == '__main__':
    main()
