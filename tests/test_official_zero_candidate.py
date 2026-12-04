import ast
from pathlib import Path
from types import SimpleNamespace
from enum import IntEnum
from calibration.contact_latch import ContactLatch

import numpy as np
import pytest

SOURCE = Path(__file__).resolve().parents[1] / 'generated/official_zero_review_20261103/zero_measurement_candidate.py'


def functions(clock=lambda: 0.):
    tree = ast.parse(SOURCE.read_text())
    selected = [n for n in tree.body if isinstance(n, ast.FunctionDef)
                and n.name in ('bump_to_limit', '_hit_thresholds', 'run_calibration', 'component_index', 'motion_io')]
    namespace = {'np': np, 'time': SimpleNamespace(monotonic=clock), 'ContactLatch': ContactLatch}
    exec(compile(ast.Module(body=selected, type_ignores=[]), str(SOURCE), 'exec'), namespace)
    return namespace


def test_hardware_entry_refuses_before_sdk_use():
    with pytest.raises(RuntimeError, match='Hardware entry disabled'):
        functions()['run_calibration']('can0', 'right_arm', 'v1')


def test_missing_freshness_guard_refuses_before_motor_access():
    with pytest.raises(RuntimeError, match='not bound'):
        functions()['bump_to_limit'](None, None, 0)


@pytest.mark.parametrize('stale', [True, False])
def test_stale_or_timeout_refuses_before_first_command(stale):
    times = iter([0., 0. if stale else 31.])
    motor = SimpleNamespace(get_position=lambda: 0.)
    component = SimpleNamespace(get_motors=lambda: [motor] * 7)
    with pytest.raises(RuntimeError, match='stale' if stale else 'timed out'):
        functions(lambda: next(times))['bump_to_limit'](
            None, component, 0, feedback_fresh=lambda _: not stale,
            abort_hold=lambda: None, max_travel_rad=1., torque_abort=6., kp=280.)


def test_unbound_support_or_travel_refuses_before_motor_access():
    with pytest.raises(RuntimeError, match='support guards'):
        functions()['bump_to_limit'](None, None, 0, feedback_fresh=lambda _: True)


@pytest.mark.parametrize('travel,torque,reason', [(.001, 0., 'travel'), (1., 7., 'torque')])
def test_motion_bounds_request_support_before_any_command(travel, torque, reason):
    held = []
    motor = SimpleNamespace(get_position=lambda: 0., get_torque=lambda: torque)
    component = SimpleNamespace(get_motors=lambda: [motor] * 7)
    with pytest.raises(RuntimeError, match=reason):
        functions()['bump_to_limit'](
            None, component, 0, feedback_fresh=lambda _: True,
            abort_hold=lambda: held.append(True), max_travel_rad=travel, torque_abort=6., kp=280.)
    assert held == [True]


@pytest.mark.parametrize('failure', ['send', 'receive'])
def test_transport_failure_requests_support_without_retry(failure):
    held, calls = [], []
    def send(*args):
        calls.append('send')
        if failure == 'send':
            raise OSError('send failed')
    def receive():
        calls.append('receive')
        raise OSError('receive failed')
    with pytest.raises(OSError):
        functions()['motion_io'](SimpleNamespace(recv_all=receive),
                                 SimpleNamespace(mit_control_one=send), 0, object(),
                                 lambda: held.append(True))
    assert held == [True]
    assert calls == (['send'] if failure == 'send' else ['send', 'receive'])


def test_candidate_has_no_persistent_zero_call():
    tree = ast.parse(SOURCE.read_text())
    assert not any(isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)
                   and n.func.attr == 'set_zero_all' for n in ast.walk(tree))


def test_joint_and_gripper_are_distinct_and_keep_component_indices():
    tree = ast.parse(SOURCE.read_text())
    selected = [n for n in tree.body if
                isinstance(n, ast.ClassDef) and n.name == 'JointID' or
                isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and
                t.id == 'MECH_LIM_V1' for t in n.targets)]
    namespace = {'IntEnum': IntEnum, 'np': np}
    exec(compile(ast.Module(body=selected, type_ignores=[]), str(SOURCE), 'exec'), namespace)
    joint = namespace['JointID']
    assert joint.J1 != joint.GRIPPER
    assert np.allclose(np.rad2deg(namespace['MECH_LIM_V1'][joint.J1]), [-80, 200])
    assert np.allclose(np.rad2deg(namespace['MECH_LIM_V1'][joint.GRIPPER]), [-60, 0])
    index = functions()['component_index']
    assert [index(j) for j in joint] == [0, 1, 2, 3, 4, 5, 6, 0]
