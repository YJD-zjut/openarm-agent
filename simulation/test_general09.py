"""Local checks, no service calls."""
import unittest
from general09 import Body, Monitor, np


class TestGeneral(unittest.TestCase):
    def test_update(self):
        m = Monitor()
        for y, event in [
            (25, "watch"),
            (1, "retain"),
            (24, "watch"),
            (25, "provisional"),
            (0, "rollback"),
            (55, "outside_domain"),
        ]:
            self.assertEqual(m.update(np.array([0.0, y])), event)
        np.testing.assert_array_equal(m.bias, [0.0, 0.0])

    def test_grip(self):
        b = Body.__new__(Body)
        x = dict(height=0.052, edge=False, span=[0.105, 0.043])
        self.assertEqual(b.orientations(x), [0, -180])
        for new in [dict(span=[0.1, 0.1]), dict(edge=True), dict(height=0.03)]:
            with self.assertRaises(ValueError):
                b.orientations(dict(x, **new))

    def test_identity(self):
        b = Body.__new__(Body)
        b.snap = "fresh"
        with self.assertRaisesRegex(ValueError, "invalid_snapshot"):
            b.preview("expired", "d415", 0)
        b.latest = np.zeros(3)
        from types import SimpleNamespace

        b.planner = SimpleNamespace(allowed=None)
        b.layout = {"block0": 18, "block1": 25}
        b.d = SimpleNamespace(qpos=np.zeros(32))
        with self.assertRaisesRegex(ValueError, "association_uncertain"):
            b.arm_contact()
        self.assertIsNone(b.planner.allowed)
