#!/usr/bin/env python3
"""Passive raw CAN recorder; never sends a frame or changes a controller.

Phase file is a JSON object {"phase": "..."}; update it from the reviewed
executor at phase transitions. Raw timestamps are host receive monotonic times.
ROS state/status must additionally be recorded by rosbag during approved runs.
"""
import argparse
import json
from pathlib import Path
import socket
import struct
import time


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--bus', default='can0', choices=['can0', 'can1'])
    p.add_argument('--duration', type=float, required=True)
    p.add_argument('--phase-file', type=Path)
    p.add_argument('--output', type=Path, required=True)
    args = p.parse_args()
    if not 0 < args.duration <= 600:
        p.error('duration must be in (0,600] seconds')
    with args.output.open('x') as out, socket.socket(socket.PF_CAN, socket.SOCK_RAW, socket.CAN_RAW) as bus:
        bus.setsockopt(socket.SOL_CAN_RAW, socket.CAN_RAW_FD_FRAMES, 1)
        bus.bind((args.bus,))
        bus.settimeout(.1)
        end = time.monotonic()+args.duration
        count = 0
        while time.monotonic() < end:
            phase = 'readonly_audit'
            if args.phase_file:
                try:
                    phase = json.loads(args.phase_file.read_text())['phase']
                    if not isinstance(phase, str) or not phase:
                        raise ValueError('invalid phase')
                except (OSError, ValueError, KeyError):
                    phase = 'INVALID_PHASE'
            try:
                packet = bus.recv(72)
            except socket.timeout:
                continue
            ident, size = struct.unpack_from('=IB', packet)
            out.write(json.dumps(dict(t=time.monotonic(), wall_ns=time.time_ns(),
                         bus=args.bus, phase=phase, id=ident & 0x1fffffff,
                         can_flags=ident & 0xe0000000,
                         data=packet[8:8+size].hex()))+'\n')
            count += 1
        print(json.dumps(dict(passive_only=True, frames=count, bus=args.bus,
                              output=str(args.output))))


if __name__ == '__main__':
    main()
