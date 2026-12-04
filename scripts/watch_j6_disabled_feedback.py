"""Display disabled J6 feedback; transmit only the SDK's state-read request."""
import argparse
import json
import math
from pathlib import Path
import socket
import struct
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.read_motor_encoding_parameters import require_driver_stopped
from scripts.check_can_motor_feedback import decode_position_rad


def state_query_frame():
    return struct.pack('=IBB2x64s', 0x7ff, 8, 1, bytes([6, 0, 0xcc, 0, 0, 0, 0, 0]))


def parse_disabled_feedback(frame):
    if len(frame) < 16:
        return None
    ident, size = struct.unpack_from('=IB', frame)
    if ident != 0x16 or size != 8:
        return None
    data = frame[8:16]
    if data[0] & 15 != 6:
        return None
    if data[0] >> 4 != 0:
        raise RuntimeError('J6 is not DISABLED. Stop manual movement; no disable command sent.')
    return decode_position_rad(data), data.hex()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--duration', type=float, default=600)
    args = parser.parse_args()
    require_driver_stopped()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    print('J6 DISABLED FEEDBACK ONLY - no enable, zero, parameter write or motion.')
    print('Keep bringup stopped. Move gently only after DISABLED is shown.')
    print('Marker 0.693 rad = 39.71 deg is a reference, NOT a motion target.')
    print('Stop if resistance is felt. Ctrl+C closes this reader.', flush=True)
    minimum, maximum = math.inf, -math.inf
    started = time.monotonic()
    with args.output.open('x', buffering=1) as output, socket.socket(socket.PF_CAN, socket.SOCK_RAW, socket.CAN_RAW) as bus:
        bus.setsockopt(socket.SOL_CAN_RAW, socket.CAN_RAW_FD_FRAMES, 1)
        bus.bind(('can0',))
        bus.settimeout(.15)
        try:
            while time.monotonic() - started < args.duration:
                require_driver_stopped()
                cycle = time.monotonic()
                try:
                    bus.send(state_query_frame())
                    value = None
                    deadline = cycle + .2
                    while time.monotonic() < deadline:
                        value = parse_disabled_feedback(bus.recv(72))
                        if value is not None:
                            break
                    if value is None:
                        raise socket.timeout()
                except (socket.timeout, OSError) as error:
                    print('\rNO FRESH FEEDBACK - stop manual movement. Check power/CAN.        ', end='', flush=True)
                    output.write(json.dumps({'event': 'feedback_missing', 'time': time.time(), 'error': str(error)}) + '\n')
                    time.sleep(1)
                    continue
                q, raw = value
                minimum, maximum = min(minimum, q), max(maximum, q)
                output.write(json.dumps({'timestamp': time.time(), 'monotonic': time.monotonic(), 'joint': 6,
                                         'q_rad': q, 'q_deg': math.degrees(q), 'state': 0, 'raw_hex': raw}) + '\n')
                print(f'\rJ6 {q:+.4f} rad | {math.degrees(q):+6.2f} deg | DISABLED | marker +39.71 deg ', end='', flush=True)
                time.sleep(max(0, .2 - (time.monotonic() - cycle)))
        except KeyboardInterrupt:
            pass
        finally:
            print('\nReader stopped. No motor enable/disable or motion command was sent.', flush=True)
            if minimum < math.inf:
                print(f'Observed feedback range: {minimum:.4f} .. {maximum:.4f} rad', flush=True)


if __name__ == '__main__':
    main()
