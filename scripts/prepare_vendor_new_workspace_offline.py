#!/usr/bin/env python3
"""Prepare a separate pristine core workspace from the new manufacturer ZIP."""

import hashlib
import json
from pathlib import Path
import zipfile


def digest(path):
    value = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(1048576), b''):
            value.update(block)
    return value.hexdigest()


def main():
    root = Path(__file__).resolve().parents[1]
    archive = Path('/home/yjd/ros2_ws(1).zip')
    expected = '82d45971c3093968f820a6f3fd349293cae13a1043bbc89d063307f074d56b87'
    if digest(archive) != expected:
        raise RuntimeError('Archive changed since review; refusing an unreviewed build input')
    output = root / 'generated/vendor_new_source_20261022'
    output.mkdir(exist_ok=False)
    prefixes = {
        'ros2_ws/src/openarm_can/': 'openarm_can',
        'ros2_ws/src/openarm_ros2/openarm_hardware/': 'openarm_hardware',
        'ros2_ws/src/openarm_ros2/openarm_bringup/': 'openarm_bringup',
        'ros2_ws/src/openarm_teleop/': 'openarm_teleop',
    }
    records, seen = [], set()
    with zipfile.ZipFile(archive) as zipped:
        for entry in zipped.infolist():
            for prefix, package in prefixes.items():
                if not entry.filename.startswith(prefix) or entry.is_dir():
                    continue
                relative = Path(entry.filename[len(prefix):])
                if relative.is_absolute() or '..' in relative.parts:
                    raise ValueError('Unsafe archive path')
                if any(part in {'.git', 'build', 'install', 'log', '__pycache__'} for part in relative.parts):
                    continue
                if entry.file_size > 10*1024*1024 or (entry.external_attr >> 16) & 0o170000 == 0o120000:
                    raise ValueError('Unexpected selected entry type or size')
                destination = output / 'src' / package / relative
                if destination in seen:
                    raise ValueError('Duplicate archive entry')
                seen.add(destination)
                data = zipped.read(entry)
                destination.parent.mkdir(parents=True, exist_ok=True)
                destination.write_bytes(data)
                records.append({'archive_entry': entry.filename,
                                'path': str(destination.relative_to(output)),
                                'sha256': hashlib.sha256(data).hexdigest(), 'bytes': len(data)})
    (output / 'SOURCE_MANIFEST.json').write_text(json.dumps({
        'archive': str(archive), 'archive_sha256': expected,
        'source_modified': False, 'deployed': False, 'files': records}, indent=2))
    print(f'Prepared {len(records)} pristine files in {output}; no executable was started')


if __name__ == '__main__':
    main()
