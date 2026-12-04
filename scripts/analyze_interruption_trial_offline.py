#!/usr/bin/env python3
"""Analyze a saved interruption CAN trace; never connect to robot hardware."""
import argparse
import json
from pathlib import Path
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
from controllers.serial_chain_kinematics import SerialChainKinematics


def position(data, is_command):
    raw = bytes.fromhex(data)
    offset = 0 if is_command else 1
    return int.from_bytes(raw[offset:offset + 2], 'big') * 25 / 65535 - 12.5


def snapshot(rows, phase, edge, command=False):
    bus = 'can0'
    base = 1 if command else 17
    result = []
    for index in range(7):
        matches = [row for row in rows if row['bus'] == bus and row['phase'] == phase
                   and row['id'] == base + index]
        if not matches:
            raise ValueError(f'Missing {phase} joint {index + 1}')
        result.append(position(matches[0 if edge == 'first' else -1]['data'], command))
    return np.array(result)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('input', type=Path)
    args = parser.parse_args()
    data = json.loads(args.input.read_text())
    if not data['completed'] or data['fault']:
        raise ValueError('Capture is not a completed trial')
    rows = data['rows']
    q0 = snapshot(rows, 'preflight', 'last')
    qstop = snapshot(rows, 'post_publish', 'first')
    qend = snapshot(rows, 'post_publish', 'last')
    c0 = snapshot(rows, 'preflight', 'last', True)
    cend = snapshot(rows, 'post_publish', 'last', True)
    kin = SerialChainKinematics.from_urdf_file(ROOT / 'generated/v10_bimanual_stock_gravity.urdf', 'right')
    p0, pstop, pend = [kin.forward(q)[:3, 3] for q in (q0, qstop, qend)]
    result = {
        'source': str(args.input), 'note': 'Encoder and software FK, not independently measured. Per-joint samples are not simultaneous.',
        'command_change_deg': np.degrees(cend - c0).tolist(),
        'actual_change_deg': np.degrees(qend - q0).tolist(),
        'post_publish_actual_change_deg': np.degrees(qend - qstop).tolist(),
        'final_reference_minus_actual_deg': np.degrees(cend - qend).tolist(),
        'actual_tcp_change_mm': ((pend - p0) * 1000).tolist(),
        'post_publish_tcp_change_mm': ((pend - pstop) * 1000).tolist(),
        'fk_final_reference_minus_actual_mm': ((kin.forward(cend)[:3, 3] - pend) * 1000).tolist(),
    }
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
