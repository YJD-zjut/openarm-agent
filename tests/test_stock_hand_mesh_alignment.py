import struct
import tempfile
import unittest
from pathlib import Path

import numpy as np
from scripts.check_stock_hand_mesh_alignment import read_binary_stl, transform_faces, check_stationary


class MeshAlignmentTests(unittest.TestCase):
    def test_binary_stl_and_mirrored_scale(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "finger.stl"
            vertices = [0, 0, 0, 1000, 0, 0, 0, 1000, 0]
            path.write_bytes(bytes(80) + struct.pack("<I", 1) +
                             struct.pack("<12fH", 0, 0, 1, *vertices, 0))
            faces = read_binary_stl(path)
            pose = np.eye(4)
            pose[:3, 3] = [1, 2, 3]
            result = transform_faces(faces, [.001, -.001, .001], np.eye(4), pose)
            np.testing.assert_allclose(result[0], [[1, 2, 3], [2, 2, 3], [1, 1, 3]])
            path.write_bytes(path.read_bytes()[:-1])
            with self.assertRaises(ValueError):
                read_binary_stl(path)

    def test_gripper_motion_is_not_ignored(self):
        joints = {f"openarm_right_joint{i}": 0. for i in range(1, 8)}
        joints["openarm_right_finger_joint1"] = .035
        before = {"joints": joints}
        after = {"joints": dict(joints)}
        check_stationary(before, after)
        after["joints"]["openarm_right_finger_joint1"] = .038
        with self.assertRaises(ValueError):
            check_stationary(before, after)


if __name__ == "__main__":
    unittest.main()
