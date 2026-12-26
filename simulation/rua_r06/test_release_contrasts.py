"""H10-CR regression for the D009/D010/D011 release contrast.

This is an evidence-preservation test. It reads archived packets only and never
replays an unknown execution or changes release semantics.
"""
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).parent / "results"


def edge(name):
    path = ROOT / name / "edge.json"
    if not path.exists():
        path = ROOT / name / "comparison.json"
    return json.loads(path.read_text())[f"rua_r06/results/{name}"][0]


class ReleaseContrastEvidence(unittest.TestCase):
    def test_negative_controls_remain_unknown(self):
        for name in ("R06D009", "R06D010"):
            row = edge(name)
            self.assertEqual(row["status"], "unknown")
            self.assertEqual(row["body"], 21)
            self.assertEqual(row["cmd"]["release_continuity"], "hand_or_table")
            self.assertTrue(row["first_fault_context"])
            self.assertIsNotNone(row["first_fault_context"][1]["fault"])
            self.assertIsNotNone(row["later_table_sample_untrusted"])

    def test_positive_control_is_distinct(self):
        row = edge("R06D011")
        self.assertEqual(row["status"], "segment_finished")
        self.assertEqual(row["body"], 21)
        self.assertEqual(row["cmd"]["release_continuity"], "supported_open")
        self.assertEqual(row["cmd"]["release_control"], "zero_increment")
        self.assertEqual(row["first_fault_context"], [])
        self.assertIsNone(row["later_table_sample_untrusted"])

    def test_contrast_does_not_promote_unknown(self):
        self.assertNotEqual(edge("R06D009")["status"], edge("R06D011")["status"])
        self.assertNotEqual(edge("R06D010")["status"], edge("R06D011")["status"])


if __name__ == "__main__":
    unittest.main()
