#!/usr/bin/env python3
"""Compare the newly supplied manufacturer archive without executing its files."""

import difflib
import hashlib
import json
from pathlib import Path
import zipfile


def digest(path):
    result = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            result.update(block)
    return result.hexdigest()


def main():
    root = Path(__file__).resolve().parents[1]
    archive = Path('/home/yjd/ros2_ws(1).zip')
    previous = Path('/home/yjd/文档/xwechat_files/wxid_j44k8pqwfkd122_3954/msg/file/2026-03/ros2_ws_new.zip')
    output = root / 'logs/new_vendor_zip_20261022_01'
    output.mkdir(exist_ok=False)
    selected = (
        'src/openarm_ros2/openarm_hardware/',
        'src/openarm_ros2/openarm_bringup/',
        'src/openarm_can/include/', 'src/openarm_can/src/', 'src/openarm_can/examples/',
        'src/openarm_teleop/', 'src/qnbot_teleoperator/qnbot_teleoperator/openarm/',
    )
    suffixes = {'.cpp', '.hpp', '.h', '.py', '.yaml', '.yml', '.xml', '.cmake', '.sh'}
    manifest = {'new_archive': str(archive), 'new_sha256': digest(archive),
                'old_archive': str(previous), 'old_sha256': digest(previous), 'files': []}
    with zipfile.ZipFile(archive) as new, zipfile.ZipFile(previous) as old:
        def eligible(zipped):
            entries = {}
            for entry in zipped.infolist():
                if entry.is_dir() or not entry.filename.startswith('ros2_ws/'):
                    continue
                relative = Path(entry.filename[len('ros2_ws/'):])
                if relative.is_absolute() or '..' in relative.parts:
                    raise ValueError('Unsafe ZIP path')
                if any(part in {'.git', 'build', 'install', 'log', '__pycache__'} for part in relative.parts):
                    continue
                key = relative.as_posix()
                if not key.startswith(selected):
                    continue
                if relative.suffix not in suffixes and relative.name != 'CMakeLists.txt':
                    continue
                if entry.file_size > 10 * 1024 * 1024 or (entry.external_attr >> 16) & 0o170000 == 0o120000:
                    raise ValueError('Unexpected selected ZIP entry')
                if key in entries:
                    raise ValueError('Duplicate ZIP entry')
                entries[key] = entry
            return entries

        a, b = eligible(new), eligible(old)
        for relative in sorted(a.keys() | b.keys()):
            current = new.read(a[relative]) if relative in a else None
            earlier = old.read(b[relative]) if relative in b else None
            if current is None:
                status = 'removed'
            elif earlier is None:
                status = 'added'
            elif current == earlier:
                status = 'byte_identical'
            elif current.decode().splitlines() == earlier.decode().splitlines():
                status = 'line_endings_only'
            else:
                status = 'content_changed'
            manifest['files'].append({'path': relative, 'status': status,
                                      'new_sha256': hashlib.sha256(current).hexdigest() if current is not None else None,
                                      'old_sha256': hashlib.sha256(earlier).hexdigest() if earlier is not None else None})
            if current is not None:
                target = output / 'source_snapshot' / relative
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(current)
            if status == 'content_changed':
                target = output / 'diffs' / (relative + '.diff')
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(''.join(difflib.unified_diff(
                    earlier.decode().splitlines(keepends=True), current.decode().splitlines(keepends=True),
                    fromfile='old/' + relative, tofile='new_vendor/' + relative)))
        manifest['documentation_entries'] = [n for n in new.namelist() if n.startswith('ros2_ws/docs/') and not n.endswith('/')]
        for key in ['ros2_ws/docs/播放录制.md', 'ros2_ws/docs/CAN规范.md']:
            target = output / 'reference_docs' / Path(key).name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(new.read(key))
    (output / 'manifest.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2))
    counts = {}
    for row in manifest['files']:
        counts[row['status']] = counts.get(row['status'], 0) + 1
        if row['status'] in {'added', 'removed', 'content_changed'}:
            print(row['status'], row['path'])
    print(json.dumps(counts))
    print(output)


if __name__ == '__main__':
    main()
