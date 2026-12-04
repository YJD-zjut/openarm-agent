import math
import unittest

from calibration.guarded_homing import Feedback, HomingFault
from calibration.homing_hardware import HardwareRig, decode_feedback


class HardwareBoundaryTests(unittest.TestCase):
    def rig(self, drift=False, acknowledge=True):
        rig = HardwareRig.__new__(HardwareRig)
        rig.disabled = set()
        rig.targets = [0.0]*7
        rig.targets[4] = math.radians(-4.2)
        rig.last_state = Feedback(tuple(rig.targets), (0.0,)*7, (0.0,)*7, (.01,)*7)
        rig.cache = {}
        rig.clock = 0.0
        rig.now = lambda: rig.clock
        rig.commands = []
        rig.events = []
        rig.event = lambda name, **data: rig.events.append((name, data))
        rig.zero_requested = False
        def special(index, suffix):
            rig.commands.append((index, suffix))
            if suffix == 0xFE:
                rig.zero_requested = True
        rig.special = special
        def tick(dt):
            rig.clock += dt
            q = list(rig.last_state.position)
            if drift:
                q[4] += math.radians(1)
            return Feedback(tuple(q), (0.0,)*7, (0.0,)*7, (.01,)*7)
        rig.tick = tick
        def receive():
            if rig.zero_requested:
                rig.cache[5] = (0.0 if acknowledge else 1.0,)
        rig._receive = receive
        def hold(state, dt):
            rig.clock += dt
        rig._send_hold = hold
        return rig

    def test_zero_write_targets_only_selected_motor_and_coherent_reenable(self):
        rig = self.rig()
        rig.write_zero(4, math.radians(-4.2))
        self.assertEqual(rig.commands, [(4, 0xFD), (4, 0xFE), (4, 0xFC)])
        self.assertEqual(rig.targets[4], 0)
        self.assertEqual(rig.disabled, set())

    def test_drift_after_disable_prevents_zero_command(self):
        rig = self.rig(drift=True)
        with self.assertRaisesRegex(HomingFault, 'drifted'):
            rig.write_zero(4, math.radians(-4.2))
        self.assertEqual(rig.commands, [(4, 0xFD)])
        self.assertIn(4, rig.disabled)

    def test_failed_ack_does_not_blindly_reenable_or_retry_zero(self):
        rig = self.rig(acknowledge=False)
        with self.assertRaisesRegex(HomingFault, 'confirmation failed'):
            rig.write_zero(4, math.radians(-4.2))
        self.assertEqual(rig.commands, [(4, 0xFD), (4, 0xFE)])
        self.assertIn(4, rig.disabled)

    def test_motor_types_use_different_velocity_and_torque_ranges(self):
        for motor, vmax, tmax in [(1,45,54),(3,8,28),(5,30,10),(8,30,10)]:
            # Position midpoint, velocity/torque maximum, enabled status, temperatures.
            data = bytes([0x10 | motor, 0x80, 0, 0xFF, 0xFF, 0xFF, 25, 30])
            q,v,tau,status,temp = decode_feedback(data, motor)
            self.assertAlmostEqual(v, vmax)
            self.assertAlmostEqual(tau, tmax)
            self.assertEqual(status, 1)
            self.assertEqual(temp, 30)
        with self.assertRaises(HomingFault):
            decode_feedback(bytes(8), 5)


if __name__ == '__main__':
    unittest.main()
