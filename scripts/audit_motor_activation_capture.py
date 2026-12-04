"""Count activation evidence in an existing capture without CAN/ROS access."""
import argparse
from collections import Counter
import json
from pathlib import Path


def audit(rows):
    enables, disables, states, last, ordinary = Counter(), Counter(), {}, {}, Counter()
    for row in rows:
        ident = row['id']
        data = bytes.fromhex(row['data'])
        if len(data) != 8:
            continue
        if 1 <= ident <= 7:
            if data == b'\xff' * 7 + b'\xfc':
                enables[ident] += 1
            elif data == b'\xff' * 7 + b'\xfd':
                disables[ident] += 1
            elif data[:7] != b'\xff' * 7:
                ordinary[ident] += 1
        elif 17 <= ident <= 23 and data[0] & 15 == ident - 16:
            joint = ident - 16
            states.setdefault(joint, Counter())[data[0] >> 4] += 1
            last[joint] = data[0] >> 4
    return {'offline_only': True, 'captured_enable_frames': dict(enables),
            'captured_disable_frames': dict(disables), 'ordinary_commands': dict(ordinary),
            'feedback_state_counts': {j: dict(s) for j, s in states.items()},
            'last_captured_states': last,
            'all_seven_enabled_confirmed': len(last) == 7 and all(x == 1 for x in last.values()),
            'capture_is_not_send_errno_or_independent_bus_delivery_proof': True}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('capture', type=Path)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    report = audit(json.loads(line) for line in args.capture.open())
    with args.output.open('x') as output:
        json.dump(report, output, indent=2)
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()
