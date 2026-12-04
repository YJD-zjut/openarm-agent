"""Capture a stable live CAN anchor without publishing motion."""
import argparse
import json
import time
from pathlib import Path

from cartesian_outer_passive_guard import check_snapshot
from left_can_receiver_process import Receiver


def capture(output):
    receiver = Receiver(output)
    try:
        deadline = time.monotonic() + 8
        first_wire = None
        stable_since = None
        while time.monotonic() < deadline:
            try:
                snapshot = receiver.snapshot()
            except RuntimeError:
                snapshot = None
            now = time.monotonic()
            if snapshot and snapshot['fault']:
                raise RuntimeError(str(snapshot['fault']))
            if snapshot:
                ready, wire = check_snapshot(snapshot, now)
                windows = snapshot['windows']
                stable = ready and len(windows) == 7 and all(
                    window['n'] >= 50 and window['span'] <= 2 * 25 / 65535
                    for window in windows.values()
                )
                if not stable or wire != first_wire:
                    first_wire = wire
                    stable_since = now if stable else None
                elif stable_since is None:
                    stable_since = now
                elif now - stable_since >= 1:
                    actual = [snapshot['latest'][f'actual_{j}'][1]['q'] for j in range(1, 8)]
                    result = dict(actual_rad=actual, wire_rad=wire, stable_seconds=now-stable_since)
                    (output / 'anchor_capture.json').write_text(json.dumps(result, indent=2))
                    return result
            time.sleep(.025)
        raise RuntimeError('No stable seven-joint anchor within eight seconds')
    finally:
        receiver.close()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    print(json.dumps(capture(parser.parse_args().output), indent=2))
