import copy
from pathlib import Path
import sys
import unittest
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from alignment.grasp_reference import check_restored, check_sequence, read_state


class ReferenceChecks(unittest.TestCase):
    def setUp(self):
        self.state = {'joints_rad': {f'joint_{i}': 0.1 for i in range(1,8)}, 'gripper_rad': -0.4}
        self.points = [{'kind':'observation', 'state':copy.deepcopy(self.state)},
                       {'kind':'descent'}, {'kind':'grasp_success',
                       'operator_confirmed_centered_stable_grasp':True}]
        self.cfg = {'max_restore_joint_difference_deg':0.5, 'max_gripper_difference_deg':1.0}

    def test_restored_pose_is_not_physical_accuracy_claim(self):
        result = check_restored(self.points, self.state, self.cfg)
        self.assertFalse(result['physical_pose_accuracy_verified'])

    def test_no_successful_grasp_rejected(self):
        with self.assertRaises(ValueError):
            check_sequence(self.points[:-1])

    def test_unconfirmed_success_rejected(self):
        self.points[-1]['operator_confirmed_centered_stable_grasp'] = False
        with self.assertRaises(ValueError):
            check_sequence(self.points)

    def test_restored_wrong_joints_rejected(self):
        self.state['joints_rad']['joint_7'] += 0.02
        with self.assertRaises(ValueError):
            check_restored(self.points, self.state, self.cfg)

    def test_wrong_gripper_rejected(self):
        self.state['gripper_rad'] += 0.03
        with self.assertRaises(ValueError):
            check_restored(self.points, self.state, self.cfg)

    def test_nonfinite_feedback_rejected(self):
        self.state['joints_rad']['joint_1'] = float('nan')
        with self.assertRaises(ValueError):
            check_restored(self.points, self.state, self.cfg)

    def test_yaml_timestamp_can_be_saved_as_json(self):
        import json
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'state.yaml'
            path.write_text('recorded_at: 2026-10-16T11:17:52\nhas_gripper: true\ngripper_rad: -0.2\njoints_rad: {}\n')
            state=read_state(path)
            self.assertIsInstance(state['recorded_at'],str)
            json.dumps(state)


if __name__ == '__main__':
    unittest.main()
