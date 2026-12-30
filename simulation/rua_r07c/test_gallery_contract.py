"""Offline contract test for historical visual evidence delivery.
No simulator, model request, task truth, or execution authority is used."""
import io
import tempfile
import unittest
from pathlib import Path
import numpy as np
from PIL import Image
from rua_r07cm.gallery import frames


class TestGalleryContract(unittest.TestCase):
    def test_native_gallery_is_384_and_lossless_per_tile(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            for step in (5, 10, 15, 20):
                a = np.full((384, 384, 3), step, dtype=np.uint8)
                np.savez(root / f"r05-frame-{step}.npz", step=step,
                         capture_ns=10_000 + step, time=step / 20,
                         agentview=a, robot0_eye_in_hand=a[:, ::-1].copy())
            grid, sources, png = frames(root, dict(overview='agentview',
                                                    from_step=5, through_step=20),
                                        native=True)
            self.assertEqual((grid['columns'], grid['rows']), (2, 2))
            self.assertEqual(grid['tile_wh'], [192, 192])
            self.assertEqual(Image.open(io.BytesIO(png)).size, (384, 384))
            self.assertEqual([x['key'] for x in sources], [5, 10, 15, 20])
            self.assertEqual(len({x['tile_sha256'] for x in sources}), 4)

    def test_native_rejects_non_native_sensor_raster(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            a = np.zeros((512, 512, 3), dtype=np.uint8)
            np.savez(root / 'r05-frame-5.npz', step=5, capture_ns=10_005,
                     time=.25, agentview=a, robot0_eye_in_hand=a)
            with self.assertRaises(ValueError):
                frames(root, dict(overview='agentview'), native=True)

    def test_range_without_camera_uses_documented_default(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            a = np.zeros((384, 384, 3), dtype=np.uint8)
            np.savez(root / 'r05-frame-5.npz', step=5, capture_ns=10_005,
                     time=.25, agentview=a, robot0_eye_in_hand=a)
            grid, sources, png = frames(root, dict(overview='agentview',
                                                   from_step=5, through_step=5), native=True)
            self.assertEqual(grid['steps'], [5])

    def test_step_labels_are_opt_in_and_do_not_change_step_order(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            a = np.zeros((384, 384, 3), dtype=np.uint8)
            np.savez(root / 'r05-frame-5.npz', step=5, capture_ns=10_005,
                     time=.25, agentview=a, robot0_eye_in_hand=a)
            plain, _, p0 = frames(root, dict(overview='agentview'), native=True)
            labelled, _, p1 = frames(root, dict(overview='agentview', step_labels=True), native=True)
            self.assertEqual(plain['steps'], labelled['steps'])
            self.assertNotEqual(plain['image_sha256'], labelled['image_sha256'])
            self.assertNotEqual(p0, p1)
            self.assertEqual(p0, frames(root, dict(overview='agentview', step_labels=False), native=True)[2])
            for value in (0, 1, None, 'false', '0', 'true', [], {}):
                with self.subTest(value=value), self.assertRaisesRegex(ValueError, 'boolean'):
                    frames(root, dict(overview='agentview', step_labels=value), native=True)
