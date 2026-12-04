"""Offline replay and rejection checks; no ROS or CAN connection."""
import json
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from gain_quiet_window_v4 import GainQuietWindow
from analyze_mit_tracking_offline import decode_feedback

def main():
    gate = GainQuietWindow()
    count = 0
    for line in Path('logs/j3_round_Apose_to80_20261106/raw_can.jsonl').open():
        row = json.loads(line)
        joint = row['id'] - 16
        data = bytes.fromhex(row['data'])
        if 1 <= joint <= 7 and len(data) == 8:
            state = decode_feedback(data, 45 if joint <= 2 else 10 if joint <= 4 else 30,
                                    54 if joint <= 2 else 28 if joint <= 4 else 10, joint)
            gate.update(joint, row['t'], state['q'], state['v'])
            count += 1
    for name, signal in [('sustained', lambda i: (0., .06)),
                         ('hard', lambda i: (0., .11)),
                         ('position', lambda i: (i * .0004, 0.))]:
        gate = GainQuietWindow()
        try:
            for i in range(30):
                gate.update(1, i * .01, *signal(i))
        except RuntimeError:
            pass
        else:
            raise AssertionError(name)
    gate = GainQuietWindow()
    for i in range(1000):
        gate.update(3, i * .01, i * .000004, .0004)
    print(json.dumps({'historical_frames_passed': count, 'rejection_cases_passed': 3}))

if __name__ == '__main__':
    main()
