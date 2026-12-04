import copy

import pytest

from alignment.vendor_cancel_preflight import review


def baseline():
    return [dict(time=i*.1, q=[.1]*7, reference=[.1]*7,
                 both_arms=[.1]*14, ages=[.01]*4,
                 actual_stamp=i*.1, reference_stamp=i*.1) for i in range(25)]


def test_constant_reference_only():
    assert review(baseline()) == [.1]*7


def test_final_preflight_requires_new_source_sample_not_cached_snapshot():
    rows = baseline()
    with pytest.raises(ValueError):
        review([*rows, copy.deepcopy(rows[-1])])
    fresh = copy.deepcopy(rows[-1])
    for key in ['time', 'actual_stamp', 'reference_stamp']:
        fresh[key] += .02
    assert review([*rows, fresh]) == [.1]*7


@pytest.mark.parametrize('fault', ['raised', 'gap', 'moving', 'stale', 'frozen', 'other_source'])
def test_reject_before_creating_motion(fault):
    rows = copy.deepcopy(baseline())
    if fault == 'raised': rows[-1]['both_arms'][0] = .4
    if fault == 'gap': rows[-1]['reference'][0] += .002
    if fault == 'moving': rows[-1]['q'][0] += .001
    if fault == 'stale': rows[-1]['ages'][0] = 1.
    if fault == 'frozen': rows[-1]['actual_stamp'] = rows[-2]['actual_stamp']
    with pytest.raises(ValueError):
        review(rows, other_sources=fault == 'other_source')
