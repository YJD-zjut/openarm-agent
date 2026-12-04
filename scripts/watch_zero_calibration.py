#!/usr/bin/env python3
"""Display an agent-run calibration session and relay operator keys to its PTY."""
import argparse
import json
import math
import os
import select
import sys
import termios
import time
import tty
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--console', type=Path, required=True)
    parser.add_argument('--session', type=Path, required=True)
    parser.add_argument('--input-fifo', type=Path, required=True)
    args = parser.parse_args()
    original = termios.tcgetattr(sys.stdin)
    tty.setcbreak(sys.stdin.fileno())
    try:
        while True:
            screen = ['JOINT ZERO CALIBRATION',
                      'SPACE / q: pause | d: disable ONLY when supported | x: close this monitor',
                      's/w are operated by the assistant for this run.', '']
            try:
                data = json.loads(args.session.read_text())
                events = data['events']
                if events:
                    latest = events[-1]
                    screen.append('Stage: ' + latest['event'])
                    if latest['event'] == 'seek':
                        screen.append(f'J{latest["joint"]} position: {math.degrees(latest["position"]):+.2f} deg; '
                                      f'direction: {latest["direction"]:+d}')
                    if latest.get('reason'):
                        screen.append('Reason: ' + latest['reason'])
                for joint, result in data.get('results', {}).items():
                    screen.append(f'{joint} measured zero: {math.degrees(result["encoder_zero_rad"]):+.3f} deg; '
                                  f'motor zero written: {result["motor_zero_written"]}')
            except (OSError, ValueError, KeyError):
                screen.append('Waiting for fresh session log...')
            screen.append('')
            try:
                screen.extend(args.console.read_text(errors='replace').splitlines()[-12:])
            except OSError:
                pass
            sys.stdout.write('\033[2J\033[H' + '\n'.join(screen) + '\n')
            sys.stdout.flush()
            if select.select([sys.stdin], [], [], .2)[0]:
                key = sys.stdin.read(1).lower()
                if key == 'x':
                    return
                if key in (' ', 'q', 'd', '\x1b'):
                    fd = os.open(args.input_fifo, os.O_WRONLY | os.O_NONBLOCK)
                    try:
                        os.write(fd, key.encode())
                    finally:
                        os.close(fd)
    finally:
        termios.tcsetattr(sys.stdin, termios.TCSADRAIN, original)


if __name__ == '__main__':
    main()
