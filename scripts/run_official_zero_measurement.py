#!/usr/bin/env python3
"""Supervised right-v1 limit measurement. Never writes motor zero."""
import argparse
import importlib.util
import json
import math
import signal
import sys
import time
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--execute', action='store_true')
    parser.add_argument('--supported', action='store_true')
    parser.add_argument('--clear-workspace', action='store_true')
    parser.add_argument('--brake-ready', action='store_true')
    args = parser.parse_args()
    if not args.execute:
        print(json.dumps({'mode': 'preview', 'arm': 'right', 'version': 'v1',
                          'zero_write_possible': False, 'automatic_motion': False,
                          'operation': 's before each movement; q pauses; d disables only in hold'}, indent=2))
        return
    if not sys.stdin.isatty() or not all((args.supported, args.clear_workspace, args.brake_ready)):
        parser.error('Interactive terminal, supported arm, clear sweep and operator brake required')

    import fcntl
    import numpy as np
    import PyKDL as kdl
    import openarm_can as oa
    from guarded_zero_calibration import Keys, reject_other_writers
    from calibration.passive_homing_feedback import PassiveCANFeedback
    from calibration.retained_homing_support import RetainedHomingSupport
    from calibration.measured_homing_session import MeasuredHomingSession
    from calibration.homing_hardware import make_gravity_chain
    reject_other_writers()
    lock = open('/tmp/openarm_can0_zero_calibration.lock', 'a')
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    if not hasattr(oa.MotorType, 'DM4340_48V'):
        raise RuntimeError('Reviewed VMAX10 motor profile unavailable in loaded SDK')
    spec = importlib.util.spec_from_file_location('measurement_candidate', ROOT / 'generated/official_zero_review_20261103/zero_measurement_candidate.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    feedback = PassiveCANFeedback('can0')
    robot = oa.OpenArm('can0', True)
    robot.init_arm_motors([oa.MotorType.DM8009]*2 + [oa.MotorType.DM4340_48V]*2 + [oa.MotorType.DM4310]*3,
                          list(range(1, 8)), list(range(17, 24)))
    robot.init_gripper_motor(oa.MotorType.DM4310, 8, 24)
    robot.set_callback_mode_all(oa.CallbackMode.STATE)
    deadline = time.monotonic()+3
    while True:
        robot.refresh_all()
        robot.recv_all()
        try:
            initial = feedback.require_all(enabled=False)
            break
        except RuntimeError:
            if time.monotonic() >= deadline:
                feedback.close()
                raise
            time.sleep(.02)
    output = ROOT / 'logs' / time.strftime('official_measurement_%Y%m%d_%H%M%S.jsonl')
    if any(abs(initial[i]['position']) > math.radians(15) for i in (0, 1, 3)):
        feedback.close()
        raise RuntimeError('Calibration must start at supported near-hanging posture')
    positions = []
    until = time.monotonic()+1.
    while time.monotonic() < until:
        robot.refresh_all()
        robot.recv_all()
        rows = feedback.require_all(enabled=False)
        positions.append([row['position'] for row in rows])
        time.sleep(.02)
    if np.max(np.ptp(positions, axis=0)) > math.radians(.15):
        feedback.close()
        raise RuntimeError('Initial arm is moving; no enable sent')
    initial = rows
    log = output.open('x', buffering=1)
    def event(kind, **data):
        log.write(json.dumps({'time': time.time(), 'event': kind, **data})+'\n')
    event('pre_enable', states=initial, sdk=str(oa.__file__), zero_write=False)
    chain = make_gravity_chain(ROOT / 'generated/v10_bimanual_stock_gravity.urdf')
    solver = kdl.ChainDynParam(chain, kdl.Vector(0, 0, -9.81))
    gravity = np.zeros(7)
    caps = np.array([6., 6., 3.5, 3.5, 2., 1.5, 1.5])
    kp, kd = [60, 60, 20, 20, 10, 10, 10], [1.5, 1.5, .5, .5, .2, .2, .2]
    def encode(row):
        return oa.MITParam(*row)
    support = RetainedHomingSupport(
        lambda rows: robot.get_arm().mit_control_all([encode(row) for row in rows]),
        lambda row: robot.get_gripper().mit_control_all([encode(row)]),
        [(kp[i], kd[i], initial[i]['position'], 0., 0.) for i in range(7)],
        (2., .08, initial[7]['position'], 0., 0.))
    latest = initial
    active_identity = None
    checkpoint_positions = None
    last_log = 0.
    cancel_requested = False
    def interrupt(*_):
        nonlocal cancel_requested
        cancel_requested = True
    signal.signal(signal.SIGINT, interrupt)
    signal.signal(signal.SIGTERM, interrupt)
    period = .02
    def sample():
        nonlocal latest, last_log
        if cancel_requested:
            raise RuntimeError('Operator signal: pause and retain support')
        robot.refresh_all()
        robot.recv_all()
        latest = feedback.require_all(enabled=True)
        if checkpoint_positions is not None:
            if any(abs(latest[i]['position']-checkpoint_positions[i]) > math.radians(2)
                   for i in range(8) if i != active_identity):
                raise RuntimeError('Non-selected joint moved beyond stage guard')
        if time.monotonic()-last_log >= .05:
            event('feedback', states=latest, commands=support.arm_commands,
                  gripper_command=support.gripper_command)
            last_log = time.monotonic()
        return latest
    def gravity_update():
        q, tau = kdl.JntArray(7), kdl.JntArray(7)
        for i in range(7):
            q[i] = latest[i]['position']
        if solver.JntToGravity(q, tau) < 0:
            raise RuntimeError('Gravity solve failed')
        desired = np.clip([.75*tau[i] for i in range(7)], -caps, caps)
        gravity[:] += np.clip(desired-gravity, -.02, .02)
        rows = []
        for i, row in enumerate(support.arm_commands):
            rows.append((*row[:4], float(gravity[i])))
        support.arm_commands = tuple(rows)

    with Keys() as keys:
        def service_sleep(seconds):
            end = time.monotonic()+seconds
            while time.monotonic() < end:
                sample()
                if not support.frozen:
                    gravity_update()
                support.refresh()
                key = keys.read()
                if key in ('q', ' ', '\x1b', 'd'):
                    raise RuntimeError('Operator requested pause; support retained')
                time.sleep(min(period, max(0., end-time.monotonic())))
        def fresh(identity):
            sample()
            if keys.read() in ('q', ' ', '\x1b', 'd'):
                raise RuntimeError('Operator pause')
            return True
        def checkpoint(identity, phase):
            nonlocal active_identity, checkpoint_positions
            checkpoint_positions = None
            active_identity = identity
            label = 'gripper' if identity == 7 else f'J{identity+1}'
            print(f'{label} {phase}: s to proceed; q/space pauses. No zero will be written.', flush=True)
            event('checkpoint', identity=identity, phase=phase, states=latest)
            while True:
                sample()
                gravity_update()
                support.refresh()
                key = keys.read()
                if key == 's':
                    checkpoint_positions = [row['position'] for row in latest]
                    return
                if key in ('q', ' ', '\x1b', 'd'):
                    raise RuntimeError('Operator pause at checkpoint')
                time.sleep(period)
        # Proxy state comes from independently timestamped CAN, never cached SDK copies.
        class Motor:
            def __init__(self, identity): self.identity = identity
            def get_position(self): return latest[self.identity]['position']
            def get_velocity(self): return latest[self.identity]['velocity']
            def get_torque(self):
                return latest[self.identity]['effort'] - (gravity[self.identity] if self.identity < 7 else 0.)
        arm = SimpleNamespace(get_motors=lambda: [Motor(i) for i in range(7)])
        grip = SimpleNamespace(get_motors=lambda: [Motor(7)])
        module.time = SimpleNamespace(monotonic=time.monotonic, sleep=service_sleep)
        original_move, original_search = module.interpolate, module.bump_to_limit
        def move(robot_arg, component, identity, delta, **kwargs):
            kwargs['interp_time'] = max(kwargs.get('interp_time', 2.), abs(delta)/math.radians(5))
            kwargs['feedback_fresh'] = fresh
            return original_move(robot_arg, component, identity, delta, **kwargs)
        def search(robot_arg, component, identity, **kwargs):
            kwargs['step_deg'] = math.copysign(.02, kwargs.get('step_deg', .2))
            if int(identity) == 7:
                kwargs['kp'], kwargs['kd'] = 10., .9
            kwargs['feedback_fresh'] = fresh
            direction = math.copysign(1., kwargs['step_deg'])
            index = 0 if int(identity) == 7 else int(identity)
            before = component.get_motors()[index].get_position()
            print('Before contact search: back off 3 degrees opposite search direction.', flush=True)
            event('search_backoff', identity=int(identity), direction=-direction,
                  before=before)
            original_move(robot_arg, component, identity, -direction*math.radians(3),
                          kp=kwargs.get('kp', 45.), kd=kwargs.get('kd', 1.2),
                          interp_time=2., feedback_fresh=fresh,
                          abort_hold=kwargs['abort_hold'],
                          max_travel_rad=math.radians(5))
            fresh(identity)
            after = component.get_motors()[index].get_position()
            if -direction*(after-before) < math.radians(.5):
                raise RuntimeError('Backoff actual motion insufficient; contact search refused')
            return original_search(robot_arg, component, identity, **kwargs)
        module.interpolate, module.bump_to_limit = move, search
        spans = [280, 200, 180, 140, 180, 90, 180, 60]
        profiles = {i: dict(max_travel_rad=math.radians(spans[i]+5),
                            torque_abort=7. if i == 0 else 3. if i < 7 else 1.,
                            timeout_sec=120.) for i in range(8)}
        session = MeasuredHomingSession(module, feedback, support, profiles, checkpoint,
                                       lambda p: (p.kp, p.kd, p.q, p.dq,
                                                  p.tau + (float(gravity[active_identity])
                                                           if active_identity is not None and active_identity < 7 else 0.)))
        enabled = False
        try:
            print('PRE-ENABLE: support the arm, clear full sweep, keep brake ready. '
                  'Press s to enable measured-pose hold; q cancels without enable.', flush=True)
            while True:
                if cancel_requested:
                    raise RuntimeError('Cancelled before enable')
                robot.refresh_all()
                robot.recv_all()
                rows = feedback.require_all(enabled=False)
                if max(abs(rows[i]['position']-initial[i]['position']) for i in range(8)) > .003:
                    raise RuntimeError('Initial pose changed before enable; restart from fresh state')
                key = keys.read()
                if key == 's':
                    break
                if key in ('q', ' ', '\x1b', 'd'):
                    raise RuntimeError('Operator cancelled before enable')
                time.sleep(period)
            if cancel_requested:
                raise RuntimeError('Operator cancelled before motor enable')
            enabled = True
            robot.enable_all()
            support.refresh()
            time.sleep(.05)
            service_sleep(3.)
            # Every primitive needs an explicit s; no unattended full sweep.
            result = session.run_right(robot, arm, grip)
            event('measurement_completed', result=result)
            print('Measurement completed. ZERO NOT WRITTEN. Holding.', flush=True)
        except BaseException as error:
            event('paused_fault', reason=repr(error))
            print(f'PAUSED: {error}. Use physical brake if motion is abnormal.', flush=True)
        finally:
            if enabled:
                print('Holding last complete command. d disables ONLY while supported.', flush=True)
                while True:
                    try:
                        support.hold_once()
                    except BaseException as error:
                        print(f'HOLD TRANSMISSION FAILED: {error}; use physical brake/support.', flush=True)
                    if keys.read() == 'd':
                        robot.disable_all()
                        event('operator_disabled', zero_written=False)
                        break
                    time.sleep(period)
            feedback.close()
            log.close()


if __name__ == '__main__':
    main()
