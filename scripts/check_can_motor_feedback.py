#!/usr/bin/env python3
"""Read motor states using the SDK's 0x7ff/0xcc query; never enable motors."""
import socket
import struct
import subprocess
import time
import argparse
import json
from pathlib import Path


def decode_position_rad(data):
    raw = (data[1] << 8) | data[2]
    return -12.5 + raw * (25.0 / 65535.0)


def capture_feedback(interfaces=('can0', 'can1'), rounds=3, verbose=True):
    check = subprocess.run(
        ['pgrep', '-f', r'^/opt/ros/[^/]+/lib/controller_manager/ros2_control_node( |$)'],
        capture_output=True,
    )
    if check.returncode != 1:
        raise SystemExit('Stop the hardware driver before direct CAN feedback checks')
    snapshot = {'mode': 'state_query_only', 'buses': {}}
    for interface in interfaces:
        received = {}
        with socket.socket(socket.AF_CAN, socket.SOCK_RAW, socket.CAN_RAW) as sock:
            sock.setsockopt(socket.SOL_CAN_RAW, socket.CAN_RAW_FD_FRAMES, 1)
            sock.bind((interface,))
            sock.settimeout(.1)
            for _ in range(rounds):
                for motor in range(1, 9):
                    data = bytes([motor, 0, 0xCC, 0, 0, 0, 0, 0])
                    sock.send(struct.pack('=IBB2x64s', 0x7FF, 8, 1, data))
                deadline = time.monotonic() + .4
                while time.monotonic() < deadline:
                    try:
                        frame = sock.recv(72)
                    except socket.timeout:
                        continue
                    canid = struct.unpack_from('=I', frame)[0] & 0x1fffffff
                    if 0x11 <= canid <= 0x18 and frame[4] == 8:
                        data = frame[8:16]
                        if data[0] & 0x0f == canid - 0x10:
                            received[canid] = data
        missing = [hex(i) for i in range(0x11, 0x19) if i not in received]
        states = {hex(k): hex(v[0] >> 4) for k, v in sorted(received.items())}
        if verbose or missing:
            print(f'{interface}: responses={len(received)}/8 missing={missing} status={states}', flush=True)
        if missing or any(data[0] >> 4 not in (0, 1) for data in received.values()):
            raise SystemExit('Motor feedback missing or abnormal; bringup refused')
        joints = [decode_position_rad(received[motor]) for motor in range(0x11, 0x18)]
        snapshot['buses'][interface] = {'joints_rad': joints,
                                         'gripper_motor_rad': decode_position_rad(received[0x18])}
        if verbose:
            print(f'{interface}: joints_rad={[round(value, 4) for value in joints]}', flush=True)
    return snapshot


def main():
    parser = argparse.ArgumentParser(description='Read motor feedback without enabling motors')
    parser.add_argument('--output', type=Path, help='Optional JSON snapshot of measured joint positions')
    args = parser.parse_args()
    snapshot = capture_feedback()
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(snapshot, indent=2) + '\n', encoding='utf-8')
        print(f'snapshot={args.output}', flush=True)
    print('MOTOR_FEEDBACK_CHECK_OK: state queries only', flush=True)


if __name__ == '__main__':
    main()
