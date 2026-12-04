#!/usr/bin/env python3
"""Inspect historical files and ELF metadata; never import robot packages."""

import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import zipfile


def sha(data):
    return hashlib.sha256(data).hexdigest()


def command(*args):
    return subprocess.check_output(args, text=True)


def sections(path):
    data = path.read_bytes()
    result = {}
    for line in command('readelf', '-SW', str(path)).splitlines():
        match = re.match(r'\s*\[\s*\d+\]\s+(\S+)\s+\S+\s+[0-9a-fA-F]+\s+([0-9a-fA-F]+)\s+([0-9a-fA-F]+)', line)
        if match and match[1] in {'.text', '.rodata', '.data', '.dynsym', '.dynstr'}:
            offset, size = int(match[2], 16), int(match[3], 16)
            result[match[1]] = {'bytes': size, 'sha256': sha(data[offset:offset + size])}
    return result


def main():
    root = Path(__file__).resolve().parents[1]
    ws = Path('/home/yjd/ros2_ws')
    out = root / 'logs/ros2_ws_history_20261022_01'
    out.mkdir(exist_ok=False)
    archive = Path('/home/yjd/文档/xwechat_files/wxid_j44k8pqwfkd122_3954/msg/file/2026-03/ros2_ws_new.zip')
    suffixes = {'.cpp', '.hpp', '.h', '.py', '.xml', '.yaml', '.yml', '.xacro', '.urdf', '.cmake'}
    packages = ['src/openarm_can', 'src/openarm_ros2/openarm_hardware',
                'src/openarm_ros2/openarm_bringup', 'src/openarm_teleop',
                'src/qnbot_teleoperator', 'openarm_sdk']
    report = {'workspace': str(ws), 'head': command('git', '-C', str(ws), 'rev-parse', 'HEAD').strip(),
              'archive_comparison': {}, 'binary_comparison': {}}
    with zipfile.ZipFile(archive) as zipped:
        names = set(zipped.namelist())
        for package in packages:
            records = []
            for source in sorted((ws / package).rglob('*')):
                if not source.is_file() or source.is_symlink():
                    continue
                relative = source.relative_to(ws)
                if any(part in {'.git', 'build', 'install', 'log', '__pycache__'} for part in relative.parts):
                    continue
                if source.suffix not in suffixes and source.name != 'CMakeLists.txt':
                    continue
                key = 'ros2_ws/' + relative.as_posix()
                data = source.read_bytes()
                records.append({'path': str(relative), 'sha256': sha(data),
                                'zip_status': ('same' if zipped.read(key) == data else 'different')
                                if key in names else 'not_in_zip'})
            report['archive_comparison'][package] = records

    selected = [
        'build/openarm_hardware/CMakeCache.txt',
        'build/openarm_hardware/CMakeFiles/openarm_hardware.dir/link.txt',
        'build/openarm_can/CMakeCache.txt',
        'src/openarm_ros2/openarm_bringup/launch/openarm.bimanual.launch.py',
        'src/openarm_ros2/openarm_bimanual_moveit_config/config/moveit_controllers.yaml',
        'src/openarm_teleop/control/gravity_compasation.cpp',
        'src/openarm_teleop/src/controller/control.cpp',
        'src/openarm_teleop/config/follower.yaml',
        'src/qnbot_teleoperator/qnbot_teleoperator/openarm_hardware_control_node.py',
        'src/qnbot_teleoperator/qnbot_teleoperator/forward_position_to_joint_trajectory_bridge_node.py',
    ]
    for relative in selected:
        target = out / 'snapshot' / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ws / relative, target)
    for label, relative in [('build', 'build/openarm_hardware/libopenarm_hardware.so'),
                            ('install', 'install/openarm_hardware/lib/libopenarm_hardware.so')]:
        path = ws / relative
        report['binary_comparison'][label] = {'sha256': sha(path.read_bytes()),
                                              'sections': sections(path)}
        (out / (label + '_elf_notes.txt')).write_text(command('readelf', '-n', str(path)))
        (out / (label + '_elf_dynamic.txt')).write_text(command('readelf', '-d', str(path)))
    for revision in ['36a5f4e', '0f65eb6', 'f11b976']:
        (out / (revision + '_hardware_changes.diff')).write_text(command(
            'git', '-C', str(ws), 'show', '--format=fuller', revision, '--',
            'src/openarm_ros2/openarm_hardware/src/v10_simple_hardware.cpp',
            'src/openarm_ros2/openarm_hardware/include/openarm_hardware/v10_simple_hardware.hpp'))
    (out / 'source_git_status.txt').write_text(command(
        'git', '-C', str(ws), 'status', '--short', '--',
        'src/openarm_ros2', 'src/openarm_can/src', 'src/openarm_can/include',
        'src/openarm_teleop/src', 'src/openarm_description'))
    (out / 'evidence.json').write_text(json.dumps(report, indent=2))
    for package, records in report['archive_comparison'].items():
        counts = {status: sum(row['zip_status'] == status for row in records)
                  for status in ['same', 'different', 'not_in_zip']}
        print(package, counts)
    before = report['binary_comparison']['build']['sections']
    after = report['binary_comparison']['install']['sections']
    print('ELF selected section equality:', {key: before[key] == after.get(key) for key in before})
    print(out)


if __name__ == '__main__':
    main()
