#!/usr/bin/env python3
"""Passively record right-arm MIT commands and feedback without sending frames."""
import argparse
import json
from pathlib import Path
import socket
import struct
import time

from analyze_mit_tracking_offline import decode_command, decode_feedback


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        parser.error('New output required')
    rows = []
    with socket.socket(socket.PF_CAN, socket.SOCK_RAW, socket.CAN_RAW) as bus:
        bus.setsockopt(socket.SOL_CAN_RAW, socket.CAN_RAW_FD_FRAMES, 1)
        bus.bind(('can0',))
        bus.settimeout(.1)
        start = time.monotonic()
        while time.monotonic() - start < 10:
            try:
                packet = bus.recv(72)
            except socket.timeout:
                continue
            ident, size = struct.unpack_from('=IB', packet)
            ident &= 0x1fffffff
            data = packet[8:8 + size]
            if len(data) != 8:
                continue
            if 17 <= ident <= 23 and data[0] & 15 == ident - 16:
                joint = ident - 16
                kind = 'feedback'
                decoded = decode_feedback(data, 45 if joint <= 2 else 10 if joint <= 4 else 30,
                                          54 if joint <= 2 else 28 if joint <= 4 else 10, joint)
            elif 1 <= ident <= 7 and data[:7] != b'\xff' * 7:
                joint, kind = ident, 'command'
                decoded = decode_command(data, 45 if joint <= 2 else 10 if joint <= 4 else 30,
                                         54 if joint <= 2 else 28 if joint <= 4 else 10)
            else:
                continue
            rows.append({'t': time.monotonic(), 'joint': joint, 'kind': kind,
                         'raw': data.hex(), **decoded})
    report = {'passive_only': True, 'rows': rows, 'joints': {}}
    for joint in range(1, 8):
        actual = [r for r in rows if r['joint'] == joint and r['kind'] == 'feedback']
        commands = [r for r in rows if r['joint'] == joint and r['kind'] == 'command']
        if not actual or not commands:
            report['joints'][str(joint)] = {'incomplete': True}
            continue
        report['joints'][str(joint)] = {
            'actual_first_rad': actual[0]['q'], 'actual_last_rad': actual[-1]['q'],
            'actual_span_rad': max(r['q'] for r in actual) - min(r['q'] for r in actual),
            'command_span_rad': max(r['q'] for r in commands) - min(r['q'] for r in commands),
            'ff_span_sdk': max(r['ff'] for r in commands) - min(r['ff'] for r in commands),
            'states': sorted({r['state'] for r in actual}),
            'max_feedback_gap_sec': max(b['t'] - a['t'] for a, b in zip(actual, actual[1:]))}
    with args.output.open('x') as file:
        json.dump(report, file, indent=2)
    print(json.dumps(report['joints'], indent=2))


if __name__ == '__main__':
    main()
