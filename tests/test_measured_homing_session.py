from types import SimpleNamespace as NS

import pytest

from calibration.measured_homing_session import MeasuredHomingSession
from calibration.retained_homing_support import RetainedHomingSupport


def setup(fail=False):
    sent, checks = [], []
    support = RetainedHomingSupport(sent.append, lambda _: None,
                                   [(60., 1., 0., 0., 1.)]*7, (2., .1, 0., 0., 0.))
    def fresh(**kwargs):
        checks.append(kwargs)
    def move(robot, component, identity, delta, **guards):
        assert guards['feedback_fresh'](identity)
        component.mit_control_one(int(identity), (45., 1., delta, 0., 1.))
        if fail:
            raise OSError('simulated receive failure')
    def search(robot, component, identity, **guards):
        assert guards['timeout_sec'] == 30.
        return .1
    module = NS(interpolate=move, bump_to_limit=search, MECH_LIM_V1={})
    def sequence(robot, arm, gripper, limits):
        for identity in range(7):
            module.interpolate(robot, arm, identity, .01)
            module.bump_to_limit(robot, arm, identity)
        module.interpolate(robot, gripper, 7, .02)
        return 'measured'
    module._run_right_sequence = sequence
    profiles = {i: dict(max_travel_rad=1., torque_abort=6., timeout_sec=30.) for i in range(8)}
    session = MeasuredHomingSession(module, NS(require_all=fresh), support,
                                    profiles, lambda *_: None, tuple)
    return session, module, support, sent, checks, move


def test_full_mock_sequence_binds_all_guards_and_retains_final_vector():
    session, module, support, sent, checks, move = setup()
    component = NS(get_motors=lambda: [])
    result = session.run_right(None, component, component)
    assert result['measurement'] == 'measured' and not result['zero_written']
    assert not result['physical_stop_verified']
    assert sent[-1] == sent[-2]
    assert module.interpolate is move
    assert support.frozen and len(checks) > 8
    with pytest.raises(RuntimeError, match='restart'):
        session.run_right(None, component, component)


def test_fault_holds_without_reset_and_restores_original_functions():
    session, module, support, sent, checks, move = setup(fail=True)
    component = NS(get_motors=lambda: [])
    with pytest.raises(OSError):
        session.run_right(None, component, component)
    assert sent[-1] == sent[-2]
    assert support.frozen and session.failed
    assert module.interpolate is move
