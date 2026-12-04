import copy
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from analyze_whole_arm_sync import REQUIRED_CONDITIONS
from compare_whole_arm_trials import compare


def trial(source):
    return {'source_sha256': source, 'conditions': {k: 'same' for k in REQUIRED_CONDITIONS},
            'joint_metrics': [{'joint': j, 'excited': True, 'response_latency_sec': 1.0, 'motion_rmse_rad': .01, 'motion_max_abs_error_rad': .02,
                               'overshoot_vs_final_reference_rad': 0.0, 'hold_end_error_rad': .01}
                              for j in range(1, 8)]}


def test_requires_distinct_repeats_and_never_auto_approves():
    first, second = trial('a'), trial('b')
    with pytest.raises(ValueError):
        compare([first, first], [trial('c'), trial('d')])
    assert not compare([first, second], [trial('c'), trial('d')])['comparison_authorized']


def test_within_group_payload_change_rejected():
    a, b = trial('a'), trial('b')
    b = copy.deepcopy(b)
    b['conditions']['payload'] = 'different'
    with pytest.raises(ValueError):
        compare([a, b], [trial('c'), trial('d')])


def test_groups_cannot_reuse_capture():
    with pytest.raises(ValueError):
        compare([trial('a'), trial('b')], [trial('a'), trial('c')])
