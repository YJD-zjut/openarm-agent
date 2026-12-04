#!/usr/bin/env python3
"""Passively record left-arm CAN traffic; never send frames or control motion."""
import argparse
import json
from pathlib import Path
import socket
import struct
import time


def decode_state(can_id, data):
    if not 0x11 <= can_id <= 0x17 or len(data) != 8:
        return None
    motor = can_id - 0x10
    if data[0] & 0x0f != motor:
        return None
    return motor, data[0] >> 4, int.from_bytes(data[1:3], 'big') * 25 / 65535 - 12.5


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--seconds', type=float, default=5.0)
    args = parser.parse_args()
    if args.output.exists() or not 1 <= args.seconds <= 30:
        parser.error('Output must be new; observation must be 1 to 30 seconds')
    rows, last = [], {}
    start = time.monotonic()
    with socket.socket(socket.PF_CAN, socket.SOCK_RAW, socket.CAN_RAW) as bus:
        bus.setsockopt(socket.SOL_CAN_RAW, socket.CAN_RAW_FD_FRAMES, 1)
        bus.bind(('can1',))
        bus.settimeout(.1)
        while time.monotonic() - start < args.seconds:
            try:
                packet = bus.recv(72)
            except socket.timeout:
                continue
            ident, size = struct.unpack_from('=IB', packet)
            ident &= 0x1fffffff
            data = packet[8:8 + size]
            now = time.monotonic()
            if 1 <= ident <= 7:
                rows.append({'t': now - start, 'id': ident, 'raw': data.hex(), 'kind': 'command'})
            decoded = decode_state(ident, data)
            if decoded:
                motor, state, position = decoded
                rows.append({'t': now - start, 'id': ident, 'raw': data.hex(),
                             'kind': 'feedback', 'state': state, 'position_rad': position})
                last[motor] = (now, state, position)
    end = time.monotonic()
    complete = len(last) == 7 and all(end - last[i][0] < .2 and last[i][1] == 0 for i in range(1, 8))
    commands = sum(row['kind'] == 'command' for row in rows)
    joints = {}
    for motor in range(1, 8):
        samples = [row for row in rows if row['kind'] == 'feedback' and row['id'] == motor + 0x10]
        if samples:
            times = [row['t'] for row in samples]
            positions = [row['position_rad'] for row in samples]
            gaps = [times[i] - times[i - 1] for i in range(1, len(times))]
            joints[str(motor)] = {'samples': len(samples), 'states': sorted({row['state'] for row in samples}),
                                  'max_gap_sec': max(gaps, default=None),
                                  'span_rad': max(positions) - min(positions)}
    continuous = (len(joints) == 7 and all(
        j['states'] == [0] and j['max_gap_sec'] is not None and j['max_gap_sec'] < .2
        for j in joints.values()))
    result = {'mode': 'passive_only', 'duration_sec': end - start,
              'complete_fresh_disabled': complete, 'command_frames': commands,
              'continuous_disabled_feedback': continuous, 'joints': joints,
              'last_position_rad': [last[i][2] for i in range(1, 8)] if len(last) == 7 else None,
              'rows': rows, 'execution_authorized': False}
    with args.output.open('x') as file:
        json.dump(result, file, indent=2)
    print(json.dumps({k: v for k, v in result.items() if k != 'rows'}, indent=2))
    return 0 if complete and continuous and commands == 0 else 1


if __name__ == '__main__':
    raise SystemExit(main())
