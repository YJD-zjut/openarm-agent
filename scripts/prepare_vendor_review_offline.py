#!/usr/bin/env python3
"""Prepare evidence and a non-executable path prefix; never access ROS or CAN."""
import hashlib
import json
from pathlib import Path
import subprocess


def main():
    root = Path(__file__).resolve().parents[1]
    ws = root / 'generated/vendor_new_source_20261022'
    out = root / 'generated/vendor_review_20261023'
    out.mkdir(exist_ok=False)
    manifest = json.loads((ws / 'SOURCE_MANIFEST.json').read_text())
    changed = [r['path'] for r in manifest['files'] if
               hashlib.sha256((ws / r['path']).read_bytes()).hexdigest() != r['sha256']]
    if changed:
        raise RuntimeError(changed)
    binary = out / 'codec_check'
    subprocess.run(['g++', '-std=c++17', str(root / 'scripts/verify_vendor_codec_offline.cpp'),
                    '-I', str(ws / 'src/openarm_can/include'),
                    str(ws / 'install/openarm_can/lib/libopenarm_can.a'),
                    '-pthread', '-o', str(binary)], check=True)
    codec = subprocess.check_output([str(binary)], text=True)
    (out / 'codec_result.txt').write_text(codec)
    source = root / 'logs/vendor_topdown_restore_20261022_01/01_side_lift.json'
    plan = json.loads(source.read_text())
    points = plan['points'][:5]
    for index, point in enumerate(points):
        point['time_from_start_sec'] = 1.5 * index
    candidate = {'review_only': True, 'execution_authorized': False,
                 'source': str(source), 'source_sha256': hashlib.sha256(source.read_bytes()).hexdigest(),
                 'joint_names': plan['joint_names'], 'points': points,
                 'hold_observation_seconds': 10,
                 'note': 'Preserved path prefix; retiming and live start require review. No return segment.'}
    (out / 'path_prefix_review.json').write_text(json.dumps(candidate, indent=2))
    libraries = []
    for path in Path('/proc').glob('[0-9]*/maps'):
        try:
            matched = sorted({line.split()[-1] for line in path.read_text().splitlines()
                              if 'libopenarm_hardware.so' in line})
            if matched:
                libraries.append({'pid': int(path.parent.name), 'libraries': matched})
        except (PermissionError, FileNotFoundError, ProcessLookupError):
            pass
    result = {'unchanged_sources': len(manifest['files']), 'runtime_hardware_libraries': libraries,
              'motion_sent': False, 'j2_delta_rad': points[-1]['positions_rad'][1] - points[0]['positions_rad'][1],
              'isolated_build_library': str(ws / 'install/openarm_hardware/lib/libopenarm_hardware.so')}
    (out / 'evidence.json').write_text(json.dumps(result, indent=2))
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
