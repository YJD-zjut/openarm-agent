import copy
import json
import math
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
from calibration.sample_timing import validate_state_window


def snapshot(mtime, q=0.0, age=0.02):
    return {'joints_rad': {f'joint_{i}': q for i in range(1, 8)},
            '_snapshot': {'file_mtime_s': mtime, 'file_mtime_ns': round(mtime * 1e9),
                          'host_read_time_s': mtime + age}}


class StateWindowTests(unittest.TestCase):
    def check(self, rows):
        return validate_state_window(rows, [f'joint_{i}' for i in range(1, 8)],
                                     max_age_s=0.3, max_drift_rad=math.radians(0.15))

    def test_stationary_updated_state(self):
        self.assertEqual(self.check([snapshot(10), snapshot(10.1)])['state_update_count'], 2)

    def test_move_and_return_is_rejected(self):
        with self.assertRaisesRegex(ValueError, 'moved'):
            self.check([snapshot(10), snapshot(10.1, math.radians(0.3)), snapshot(10.2)])

    def test_stale_state_is_rejected(self):
        with self.assertRaisesRegex(ValueError, 'stale'):
            self.check([snapshot(10), snapshot(10.1, age=0.5)])

    def test_nonupdating_writer_is_rejected(self):
        with self.assertRaisesRegex(ValueError, 'did not update'):
            self.check([snapshot(10), snapshot(10, age=0.2)])

    def test_missing_joint_is_rejected(self):
        second = snapshot(10.1)
        del second['joints_rad']['joint_7']
        with self.assertRaisesRegex(ValueError, 'joint_7'):
            self.check([snapshot(10), second])

    def test_nan_is_rejected(self):
        with self.assertRaisesRegex(ValueError, 'invalid joint'):
            self.check([snapshot(10), snapshot(10.1, float('nan'))])

    def test_clock_reversal_is_rejected(self):
        with self.assertRaisesRegex(ValueError, 'clock changed'):
            self.check([snapshot(10), snapshot(10.1, age=-0.2)])


class CollectorTimingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        sys.path.insert(0, str(ROOT / 'scripts'))
        import collect_eye_to_hand_data
        cls.module = collect_eye_to_hand_data

    def make_collector(self, directory):
        m = self.module
        c = m.EyeToHandCollector.__new__(m.EyeToHandCollector)
        c.args = SimpleNamespace(arm='right', target='charuco', base_frame='base', ee_frame='tcp',
                                 max_save_joint_drift_deg=0.15, max_state_age_sec=0.3)
        c.use_live_state = True
        c.live_state_file = Path(directory) / 'live.yaml'
        c.save_state_window = [snapshot(10)]
        c._settle_before_save = lambda: True
        c.capture = SimpleNamespace(last_frame_timing={'host_receive_time_s': 10.105},
            read=lambda: (m.np.zeros((4, 4, 3), dtype='uint8'), m.np.zeros((4, 4)), {}, 10.105))
        c.detector = SimpleNamespace(detect=lambda *args: {'success': True, 'T_camera_target': {},
                                                          'num_corners': 20, 'num_markers': 12})
        c.pose_reader = SimpleNamespace(transform_from_joint_positions=lambda q: q)
        c.samples = []
        c.images_dir = c.depth_dir = c.session_dir = Path(directory)
        c.samples_path = Path(directory) / 'samples.jsonl'
        c.update_metadata = lambda: None
        return c

    def test_pose_and_provenance_share_nearest_snapshot(self):
        m = self.module
        chosen, later = snapshot(10.1, 0.0005), snapshot(10.2, 0.0008)
        with tempfile.TemporaryDirectory() as d:
            c = self.make_collector(d)
            with patch.object(m, 'load_live_state_payload', side_effect=[snapshot(10.03), snapshot(10.06), snapshot(10.09), chosen, later]) as reader, \
                 patch.object(m.time, 'sleep'), patch.object(m.cv2, 'imwrite', return_value=True), \
                 patch.object(m.np, 'save'), patch.object(m, 'matrix_to_dict', side_effect=lambda x: copy.deepcopy(x)):
                c.save_sample()
            row = json.loads(c.samples_path.read_text())
            self.assertEqual(reader.call_count, 5)
            self.assertEqual(row['pose_source']['live_state_joints_rad'], chosen['joints_rad'])
            self.assertEqual(row['T_base_ee']['openarm_right_joint1'], chosen['joints_rad']['joint_1'])
            self.assertFalse(row['sample_timing']['exact_exposure_state_sync_verified'])

    def test_motion_after_image_rejects_sample_before_any_write(self):
        m = self.module
        with tempfile.TemporaryDirectory() as d:
            c = self.make_collector(d)
            with patch.object(m, 'load_live_state_payload', side_effect=[snapshot(10.03), snapshot(10.06), snapshot(10.09), snapshot(10.1), snapshot(10.2, 0.03)]), \
                 patch.object(m.time, 'sleep'), patch.object(m.cv2, 'imwrite') as write_image:
                c.save_sample()
            self.assertFalse(write_image.called)
            self.assertEqual(c.samples, [])
            self.assertFalse(c.samples_path.exists())


if __name__ == '__main__':
    unittest.main()
