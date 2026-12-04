import json
from pathlib import Path

from calibration.contact_latch import ContactLatch


def test_latch_never_resumes_push_after_noisy_contact():
    gate = ContactLatch(5.)
    for i in range(8):
        gate.update(i*.05, 0., 6., True)
    assert gate.frozen
    assert not gate.update(.4, 0., 4., True)
    assert gate.frozen


def test_moving_joint_does_not_latch_on_torque_alone():
    gate = ContactLatch(5.)
    for i in range(20):
        assert not gate.update(i*.05, i*.01, 6., True)
    assert not gate.frozen


def test_recorded_j1_contact_confirms_before_recorded_abort():
    path = Path(__file__).resolve().parents[1] / 'logs/official_measurement_20261103_105059.jsonl'
    rows = [json.loads(line) for line in path.open()]
    start = next(x['time'] for x in reversed(rows) if x['event'] == 'search_backoff' and x['identity'] == 0)
    fault = next(x['time'] for x in rows if x['event'] == 'paused_fault')
    gate = ContactLatch(5.)
    confirmed = None
    for row in rows:
        if row['event'] != 'feedback' or row['time'] < start:
            continue
        state, command = row['states'][0], row['commands'][0]
        if gate.update(row['time'], state['position'],
                       -(state['effort']-command[4]), True):
            confirmed = row['time']
            break
    assert confirmed is not None and confirmed < fault


def test_quantization_hysteresis_does_not_lower_initial_trigger():
    gate = ContactLatch(2., effort_resolution=108/4095)
    for i in range(20):
        assert not gate.update(i*.05, 0., 1.96, True)
    assert not gate.frozen
    gate.update(1., 0., 2.02, True)
    assert gate.frozen
    confirmed = False
    for i in range(1, 11):
        confirmed = gate.update(1.+i*.05, 0., 1.96, True) or confirmed
    assert confirmed


def test_recorded_j2_quantized_confirmation_replay():
    path = Path(__file__).resolve().parents[1] / 'logs/official_measurement_20261103_110453.jsonl'
    rows = [json.loads(line) for line in path.open()]
    start = next(x['time'] for x in reversed(rows) if x['event'] == 'search_backoff' and x['identity'] == 1)
    fault = next(x['time'] for x in rows if x['event'] == 'paused_fault')
    gate = ContactLatch(2., effort_resolution=108/4095)
    confirmed = None
    for row in rows:
        if row['event'] != 'feedback' or row['time'] < start:
            continue
        state, command = row['states'][1], row['commands'][1]
        if gate.update(row['time'], state['position'], -(state['effort']-command[4]), True):
            confirmed = row['time']
            break
    assert confirmed is not None and confirmed < fault
