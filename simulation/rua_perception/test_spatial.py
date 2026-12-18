import unittest

from rua_perception.spatial import SpatialIntent


class SpatialIntentTest(unittest.TestCase):
    def test_relative_is_distinct_from_absolute(self):
        relative = SpatialIntent("relative_translation", "base", "s1", translation_m=(.1, 0, 0))
        absolute = SpatialIntent("absolute_pose", "base", "s1", position_m=(.1, 0, 0), quaternion_xyzw=(0, 0, 0, 1))
        self.assertEqual(relative.as_tool_value()["mode"], "relative_translation")
        self.assertEqual(absolute.as_tool_value()["mode"], "absolute_pose")
        self.assertNotIn("position_m", relative.as_tool_value())

    def test_ambiguous_fields_are_rejected(self):
        with self.assertRaises(ValueError):
            SpatialIntent("relative_translation", "base", "s1", translation_m=(.1, 0, 0), position_m=(.1, 0, 0))
        with self.assertRaises(ValueError):
            SpatialIntent("absolute_pose", "base", "s1", position_m=(.1, 0, 0), quaternion_xyzw=(0, 0, 0, 2))
        with self.assertRaises(ValueError):
            SpatialIntent("relative_translation", "world", "s1", translation_m=(.1, 0, 0))

    def test_snapshot_is_required_for_both_modes(self):
        with self.assertRaises(ValueError):
            SpatialIntent("relative_translation", "base", "", translation_m=(0, 0, 0))


if __name__ == "__main__":
    unittest.main()
