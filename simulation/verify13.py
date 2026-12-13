"""Offline regression checks. Never use oracle predicates for action decisions."""
import unittest
import numpy as np
from limits13 import check, bounds, support
from servo13 import Servo


class Contract(unittest.TestCase):
    def test_plane(self):
        for z in (0, 0.9):
            T = np.diag([1, -1, -1, 1.0])
            T[2, 3] = z + 0.6
            d = dict(
                agentview_z=np.full((128, 128), 0.6),
                agentview_K=np.eye(3),
                agentview_T=T,
            )
            self.assertAlmostEqual(support(d), z)
            d["agentview_z"][:] = 0
            with self.assertRaises(ValueError):
                support(d)

    def test_envelope(self):
        for base, z in ((0.912, 0.9), (0, 0)):
            check([0, 0, z + 0.02], base, z)
            for height in [z - 0.001, z + 0.014, base + 0.439, np.nan]:
                with self.assertRaises(ValueError):
                    check([0, 0, height], base, z)
        for val in [1, np.inf, np.nan]:
            with self.assertRaises(ValueError):
                bounds(0, val)

    def test_segment(self):
        from limits13 import preflight

        preflight([0, 0, 0.1], [[0.5, 0, 0.1]], 0, 0)
        with self.assertRaisesRegex(ValueError, "segment_exceeds"):
            preflight([0, 0, 0.1], [[0.501, 0, 0.1]], 0, 0)
        self.assertEqual(Servo({}).mode, "old")

    def test_gate(self):
        s = Servo(dict(recover=True, coeff=np.zeros((6, 3)).tolist()))
        a = np.zeros(3)
        for _ in range(2):
            s.record(a, a, a + 0.004)
        self.assertTrue(s.off)
        for _ in range(3):
            s.record(a, a, a)
        self.assertTrue(s.off)
        s.record(a, a, a)
        self.assertFalse(s.off)

    def test_commands(self):
        rng = np.random.default_rng(13)
        for mode in ["old", "feedback", "fixed", "pd"]:
            s = Servo(
                dict(
                    servo=mode,
                    coeff=rng.normal(size=(6, 3)).tolist() if mode == "fixed" else [],
                )
            )
            for d in rng.uniform(-0.03, 0.03, (500, 3)):
                _, u = s.propose(d)
                self.assertLessEqual(abs(u).max(), 0.53)


if __name__ == "__main__":
    unittest.main()
