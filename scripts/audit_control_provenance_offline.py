#!/usr/bin/env python3
"""Snapshot local control provenance without ROS calls or device access."""

import difflib
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import zipfile


def digest(path):
    result = hashlib.sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            result.update(chunk)
    return result.hexdigest()


def main():
    root = Path(__file__).resolve().parents[1]
    out = root / 'logs/control_provenance_20261022_01'
    out.mkdir(exist_ok=False)
    current = Path('/home/yjd/openarm_ws/src/openarm_ros2')
    upstream = Path('/home/yjd/openarm_repos/openarm_ros2')
    archive = Path('/home/yjd/文档/xwechat_files/wxid_j44k8pqwfkd122_3954/msg/file/2026-03/ros2_ws_new.zip')
    manifest = {'archive': {'path': str(archive), 'sha256': digest(archive)}, 'files': []}

    def snapshot(source, destination):
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, destination)
        stat = source.stat()
        manifest['files'].append({'path': str(source), 'resolved': str(source.resolve()),
                                  'sha256': digest(source), 'bytes': stat.st_size,
                                  'inode': stat.st_ino, 'mtime_ns': stat.st_mtime_ns,
                                  'snapshot': str(destination.relative_to(out))})

    selected = [
        'openarm_hardware/src/v10_simple_hardware.cpp',
        'openarm_hardware/include/openarm_hardware/v10_simple_hardware.hpp',
        'openarm_hardware/CMakeLists.txt', 'openarm_hardware/package.xml',
        'openarm_hardware/openarm_hardware.xml',
        'openarm_bringup/config/v10_controllers/openarm_v10_bimanual_controllers.yaml',
    ]
    with zipfile.ZipFile(archive) as zipped:
        for relative in selected:
            old = zipped.read('ros2_ws/src/openarm_ros2/' + relative)
            dest = out / 'historical' / relative
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(old)
            for label, base in [('current', current), ('upstream', upstream)]:
                source = base / relative
                if not source.is_file():
                    continue
                snapshot(source, out / label / relative)
                diff = ''.join(difflib.unified_diff(
                    old.decode().splitlines(keepends=True),
                    source.read_text().splitlines(keepends=True),
                    fromfile='historical/' + relative, tofile=label + '/' + relative))
                target = out / 'diffs' / label / (relative + '.diff')
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(diff)
        # Only source packages, never archived executables, initialization scripts or secrets.
        prefixes = {'ros2_ws/src/openarm_can/': 'openarm_can/',
                    'ros2_ws/src/openarm_ros2/openarm_hardware/': 'openarm_hardware/'}
        for entry in zipped.infolist():
            for prefix, package in prefixes.items():
                if not entry.filename.startswith(prefix) or entry.is_dir():
                    continue
                relative = Path(entry.filename[len(prefix):])
                if relative.is_absolute() or '..' in relative.parts:
                    raise ValueError('Unsafe archive path')
                if any(part in {'.git', 'build', 'install', 'log', '__pycache__'} for part in relative.parts):
                    continue
                if (entry.external_attr >> 16) & 0o170000 == 0o120000:
                    raise ValueError('Archive symlink rejected')
                destination = out / 'reference_ws/src' / package / relative
                destination.parent.mkdir(parents=True, exist_ok=True)
                destination.write_bytes(zipped.read(entry))

    for relative in ['openarm_hardware/include/openarm_hardware/position_integral.hpp',
                     'openarm_hardware/include/openarm_hardware/feedback_poll_gate.hpp']:
        snapshot(current / relative, out / 'current' / relative)
    pid = Path('/proc/8938')
    if pid.exists():
        (out / 'runtime_cmdline.txt').write_text((pid / 'cmdline').read_bytes().replace(b'\0', b' ').decode())
        maps = (pid / 'maps').read_text()
        (out / 'runtime_control_maps.txt').write_text('\n'.join(
            line for line in maps.splitlines() if any(name in line for name in
            ['libopenarm', 'libjoint_trajectory_controller', 'libcontroller_manager'])))
        allowed = {'AMENT_PREFIX_PATH', 'CMAKE_PREFIX_PATH', 'COLCON_PREFIX_PATH',
                   'LD_LIBRARY_PATH', 'ROS_DISTRO', 'ROS_DOMAIN_ID', 'RMW_IMPLEMENTATION',
                   'OPENARM_HW_DELIVERY_INSTALL', 'OPENARM_EXPERIMENTAL_J1_FREEZE',
                   'OPENARM_EXPERIMENTAL_JOINT1_UNWIND'}
        env = {}
        for item in (pid / 'environ').read_bytes().split(b'\0'):
            key, _, value = item.partition(b'=')
            if key.decode(errors='replace') in allowed:
                env[key.decode()] = value.decode()
        (out / 'runtime_environment.json').write_text(json.dumps(env, indent=2))
    for relative in [
        'generated/j1_freeze_bridge_20261020/install/openarm_hardware/lib/libopenarm_hardware.so',
        'generated/j1_freeze_bridge_20261020/build/openarm_hardware/CMakeCache.txt',
        'generated/j1_freeze_bridge_20261020/build/openarm_hardware/CMakeFiles/openarm_hardware.dir/link.txt',
        'generated/control_validation_20261020/install_sdk/openarm_can/lib/libopenarm_can.a',
    ]:
        snapshot(root / relative, out / 'runtime_build' / relative)
    snapshot(Path('/tmp/launch_params_2fx22bm5'), out / 'runtime_launch_params.yaml')
    manifest['upstream_head'] = subprocess.check_output(
        ['git', '-C', str(upstream), 'rev-parse', 'HEAD'], text=True).strip()
    (out / 'manifest.json').write_text(json.dumps(manifest, indent=2))
    print(out)


if __name__ == '__main__':
    main()
