import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from analyze_whole_arm_trial import analyze


def test_pairs_only_right_bus_and_recent_command():
    ranges = {j: (10, 28) for j in range(1, 8)}
    command = {'t': 1.0, 'phase': 'motion', 'bus': 'can0', 'id': 1, 'data': '8000800000800800'}
    feedback = {'t': 1.01, 'phase': 'motion', 'bus': 'can0', 'id': 17, 'data': '1180008008000000'}
    wrong_bus = dict(feedback, bus='can1')
    stale = dict(feedback, t=2.0)
    report = analyze([command, wrong_bus, feedback, stale], ranges)
    phase = report['joints']['1']['phases']['motion']
    assert phase['samples'] == 1
    assert phase['rmse_rad'] == 0
    assert report['rejected']['unpaired_feedback'] == 1
    assert report['joints']['2']['paired_samples'] == 0
