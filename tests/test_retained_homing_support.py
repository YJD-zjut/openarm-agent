import pytest

from calibration.retained_homing_support import RetainedHomingSupport


def commands():
    return [(60., 1.5, i*.1, 0., i*.2) for i in range(7)]


def test_hold_keeps_positions_gains_and_feedforward_exactly():
    arms, grippers = [], []
    original = commands()
    grip = (2., .08, .01, 0., 0.)
    support = RetainedHomingSupport(arms.append, grippers.append, original, grip)
    result = support.hold_once()
    assert arms == [tuple(original)]
    assert grippers == [grip]
    assert not result['physical_stop_verified']
    with pytest.raises(RuntimeError, match='frozen'):
        support.transmit(0, original[0])


def test_single_joint_update_keeps_other_six_and_gripper():
    arms, grippers = [], []
    original = commands()
    support = RetainedHomingSupport(arms.append, grippers.append, original, original[0])
    changed = (45., 1.2, .3, 0., 1.)
    support.transmit(3, changed)
    assert arms[0][3] == changed
    assert all(arms[0][i] == original[i] for i in range(7) if i != 3)
    support.hold_once()
    assert arms[-1] == arms[0]


def test_transport_failure_is_not_reported_as_successful_hold():
    def fail(_):
        raise OSError('CAN unavailable')
    support = RetainedHomingSupport(fail, lambda _: None, commands(), commands()[0])
    with pytest.raises(OSError):
        support.hold_once()
    assert support.transport_fault and support.frozen


@pytest.mark.parametrize('command', [(1.,), (1., 1., float('nan'), 0., 0.)])
def test_invalid_commands_rejected(command):
    with pytest.raises(ValueError):
        RetainedHomingSupport(lambda _: None, lambda _: None, commands(), command)
