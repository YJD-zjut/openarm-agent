import math
import unittest
from dataclasses import replace

from calibration.guarded_homing import (
    Feedback, GuardedHoming, HomingFault, JointProfile, verify_zero_write, zero_from_stops,
)


def profile():
    return JointProfile(4, math.radians(-90), math.radians(90), math.radians(5),
                        60, math.radians(15), math.radians(2), math.radians(3),
                        .2, 2.5, .4, math.radians(1), math.radians(.3),
                        math.radians(3), math.radians(.15))


class FakeRig:
    def __init__(self):
        self.q = [0.0] * 7
        self.q[4] = math.radians(-93.49)
        self.targets = list(self.q)
        self.t = 0
        self.age = 0
        self.detect_contact = True
        self.events = []
        self.lower = math.radians(-93.49)
        self.upper = math.radians(85.06)
        self.other_drift = False
        self.abort = False
        self.hold_called = False
        self.zero_writes = 0

    def now(self):
        return self.t

    def tick(self, period):
        if self.abort:
            raise HomingFault('operator abort')
        self.t += period
        old = list(self.q)
        for i in range(7):
            step = max(-math.radians(20)*period, min(math.radians(20)*period, self.targets[i]-self.q[i]))
            self.q[i] += step
        self.q[4] = max(self.lower, min(self.upper, self.q[4]))
        if self.other_drift and self.t > 1:
            self.q[0] = math.radians(3)
        velocity = tuple((q-o)/period for q, o in zip(self.q, old))
        torque = [0.0] * 7
        torque[4] = 12 * (self.targets[4] - self.q[4]) if self.detect_contact else 0
        self.last = Feedback(tuple(self.q), velocity, tuple(torque), (self.age,)*7)
        return self.last

    def target(self, index, q):
        self.targets[index] = q

    def hold(self, state):
        self.targets = list(state.position)

    def hold_last(self):
        self.hold_called = True
        self.targets = list(self.q)

    def contact_effort(self, index, state):
        return state.torque[index]

    def event(self, name, **data):
        if name != 'seek':
            self.events.append((name, data))


class GuardedHomingTests(unittest.TestCase):
    def test_j4_lower_reference_is_measurement_only_and_backs_off(self):
        rig = FakeRig()
        rig.lower = math.radians(-4)
        rig.upper = math.radians(140)
        rig.q[4] = math.radians(-4)
        rig.targets = list(rig.q)
        def swap(values):
            values = list(values)
            values[3], values[4] = values[4], values[3]
            return tuple(values)
        class J4Rig:
            now = rig.now
            event = rig.event
            hold_last = rig.hold_last
            def tick(self, dt):
                s = rig.tick(dt)
                return Feedback(*(swap(a) for a in (s.position, s.velocity, s.torque, s.age)))
            def target(self, index, value):
                rig.target(4 if index == 3 else index, value)
            def hold(self, state):
                rig.targets = list(swap(state.position))
            def contact_effort(self, index, state):
                return state.torque[index]
        p = replace(profile(), index=3, reference_lower=0, reference_upper=math.radians(140))
        result = GuardedHoming(J4Rig()).measure_lower_reference(p)
        self.assertAlmostEqual(math.degrees(result['lower_rad']), -4, places=3)
        self.assertFalse(result['zero_pose_verified'])
        self.assertEqual(sum(name == 'stop_contact' for name, _ in rig.events), 2)
        self.assertLess(abs(rig.q[4] - (rig.lower + p.backoff)), p.settle_tolerance)
        with self.assertRaisesRegex(HomingFault, 'No verified zero'):
            verify_zero_write(result, rig.last, p)
        result = GuardedHoming(J4Rig()).calibrate_lower_reference(p)
        self.assertTrue(result['zero_pose_verified'])
        self.assertFalse(result['motor_zero_written'])
        self.assertAlmostEqual(math.degrees(result['encoder_zero_rad']), -4, places=3)
        self.assertEqual(rig.zero_writes, 0)

    def test_j4_diagnostic_refuses_unprepared_start(self):
        rig = FakeRig()
        rig.q[3] = math.radians(75)
        rig.targets = list(rig.q)
        p = replace(profile(), index=3, reference_lower=0, reference_upper=math.radians(140))
        with self.assertRaisesRegex(HomingFault, 'within 10 degrees'):
            GuardedHoming(rig).measure_lower_reference(p)
        self.assertEqual(rig.events, [])

    def test_full_measurement_repeats_contacts_and_reaches_zero_without_writing(self):
        rig = FakeRig()
        result = GuardedHoming(rig).run(profile())
        self.assertAlmostEqual(math.degrees(result['encoder_zero_rad']), -4.215, places=4)
        self.assertLess(abs(rig.q[4]-result['encoder_zero_rad']), profile().settle_tolerance)
        self.assertEqual(sum(name == 'stop_contact' for name, _ in rig.events), 4)
        self.assertTrue(result['zero_pose_verified'])
        self.assertFalse(result['motor_zero_written'])
        self.assertEqual(rig.zero_writes, 0)
        self.assertEqual(rig.q[:4]+rig.q[5:], [0.0]*6)
        verify_zero_write(result, rig.last, profile())

    def test_contact_timeout_holds_and_never_writes(self):
        rig = FakeRig()
        rig.detect_contact = False
        with self.assertRaisesRegex(HomingFault, 'timed out'):
            GuardedHoming(rig).run(profile())
        self.assertTrue(rig.hold_called)
        self.assertEqual(rig.zero_writes, 0)

    def test_contact_confirmation_does_not_keep_increasing_stop_force(self):
        rig = FakeRig()
        p = replace(profile(), torque_abort=.30)
        result = GuardedHoming(rig).run(p)
        self.assertTrue(result['zero_pose_verified'])
        self.assertEqual(sum(name == 'stop_contact' for name, _ in rig.events), 4)

    def test_move_and_seek_use_distinct_hardware_phases(self):
        rig = FakeRig()
        phases = []
        rig.set_motion_phase = phases.append
        GuardedHoming(rig).run(profile())
        self.assertEqual(phases.count('seek'), 4)
        self.assertEqual(phases.count('move'), 6)
        self.assertEqual(phases[0], 'move')
        self.assertEqual(phases[-1], 'move')

    def test_bounded_move_overcomes_stiction_without_relaxing_arrival(self):
        rig = FakeRig()
        rig.q[4] = 0.0
        rig.targets = list(rig.q)
        original = rig.tick
        def friction_tick(dt):
            old = rig.q[4]
            displacement = rig.targets[4] - old
            threshold = math.radians(.7)
            state = original(dt)
            excess = max(0, abs(displacement) - threshold)
            movement = math.copysign(min(math.radians(20)*dt, 5*excess*dt), displacement)
            rig.q[4] = old + movement
            velocity = list(state.velocity)
            velocity[4] = movement / dt
            rig.last = Feedback(tuple(rig.q), tuple(velocity), state.torque, state.age)
            return rig.last
        rig.tick = friction_tick
        engine = GuardedHoming(rig)
        engine.profile = profile()
        engine.anchor = tuple(rig.q)
        target = math.radians(3)
        reached = engine.move(target)
        self.assertLess(abs(reached-target), profile().settle_tolerance)
        self.assertLessEqual(abs(rig.targets[4]-rig.q[4]), profile().lead)

    def test_single_torque_spikes_do_not_count_as_contact(self):
        rig = FakeRig()
        rig.detect_contact = False
        def spike(index, state):
            direction = 1 if rig.targets[index] > state.position[index] else -1
            return direction * .5 if int(rig.t / .02) % 25 == 0 else 0
        rig.contact_effort = spike
        with self.assertRaisesRegex(HomingFault, 'timed out'):
            GuardedHoming(rig).run(profile())
        self.assertTrue(rig.hold_called)

    def test_inconsistent_repeated_stops_abort_before_zero(self):
        rig = FakeRig()
        engine = GuardedHoming(rig)
        stops = iter([math.radians(-93.49), math.radians(-92.49)])
        engine.seek = lambda direction: next(stops)
        with self.assertRaisesRegex(HomingFault, 'Repeated'):
            engine.run(profile())
        self.assertTrue(rig.hold_called)

    def test_stale_feedback_refuses_start(self):
        rig = FakeRig()
        rig.age = .5
        with self.assertRaisesRegex(HomingFault, 'stale'):
            GuardedHoming(rig).run(profile())
        self.assertEqual(rig.zero_writes, 0)

    def test_stationary_position_is_not_rejected_by_velocity_quantization_noise(self):
        rig = FakeRig()
        original = rig.tick
        def noisy_tick(dt):
            s = original(dt)
            return Feedback(s.position, (math.radians(3),)*7, s.torque, s.age)
        rig.tick = noisy_tick
        state = GuardedHoming(rig).stationary_feedback()
        self.assertLess(max(abs(v) for v in state.velocity), 1e-8)

    def test_real_position_motion_is_rejected_before_start(self):
        rig = FakeRig()
        rig.targets[0] = math.radians(5)
        with self.assertRaisesRegex(HomingFault, 'position changed'):
            GuardedHoming(rig).run(profile())

    def test_nan_feedback_refused(self):
        rig = FakeRig()
        rig.age = float('nan')
        with self.assertRaisesRegex(HomingFault, 'Invalid'):
            GuardedHoming(rig).run(profile())

    def test_other_joint_motion_aborts_search(self):
        rig = FakeRig()
        rig.other_drift = True
        with self.assertRaisesRegex(HomingFault, 'Nonselected'):
            GuardedHoming(rig).run(profile())
        self.assertTrue(rig.hold_called)

    def test_wrong_mechanical_span_refuses_zero(self):
        with self.assertRaisesRegex(HomingFault, 'travel'):
            zero_from_stops(math.radians(-93), math.radians(70), profile())

    def test_excessive_offset_refuses_zero(self):
        with self.assertRaisesRegex(HomingFault, 'offset'):
            zero_from_stops(math.radians(-120), math.radians(60), profile())

    def test_reversed_or_nan_stops_refused(self):
        for endpoints in [(1, -1), (float('nan'), 1)]:
            with self.assertRaises(HomingFault):
                zero_from_stops(*endpoints, profile())

    def test_no_joint_gripper_alias(self):
        with self.assertRaises(ValueError):
            JointProfile.from_config('GRIPPER', {})

    def test_write_requires_verified_selected_zero_and_stationary_feedback(self):
        current = Feedback((0.0,)*7, (0.0,)*7, (0.0,)*7, (.01,)*7)
        with self.assertRaises(HomingFault):
            verify_zero_write({'joint':'J5'}, current, profile())
        result = {'joint':'J5', 'zero_pose_verified':True,
                  'motor_zero_written':False, 'encoder_zero_rad':0.0}
        verify_zero_write(result, current, profile())
        moved = Feedback((.1,)*7, (0.0,)*7, (0.0,)*7, (.01,)*7)
        with self.assertRaisesRegex(HomingFault, 'moved'):
            verify_zero_write(result, moved, profile())
        result['motor_zero_written'] = True
        with self.assertRaisesRegex(HomingFault, 'already'):
            verify_zero_write(result, current, profile())

    def test_incomplete_or_nan_feedback_blocks_write(self):
        result = {'joint':'J5', 'zero_pose_verified':True,
                  'motor_zero_written':False, 'encoder_zero_rad':0.0}
        for state in [Feedback((0.0,), (0.0,)*7, (0.0,)*7, (.01,)*7),
                      Feedback((0.0,)*7, (0.0,)*7, (float('nan'),)*7, (.01,)*7)]:
            with self.assertRaises(HomingFault):
                verify_zero_write(result, state, profile())

    def test_operator_abort_does_not_write(self):
        rig = FakeRig()
        original = rig.tick
        def abort_tick(dt):
            if rig.t > 1:
                raise HomingFault('operator abort')
            return original(dt)
        rig.tick = abort_tick
        with self.assertRaisesRegex(HomingFault, 'operator abort'):
            GuardedHoming(rig).run(profile())
        self.assertTrue(rig.hold_called)
        self.assertEqual(rig.zero_writes, 0)


if __name__ == '__main__':
    unittest.main()
