import hashlib
from http.server import HTTPServer
import json
from pathlib import Path
import tempfile
from threading import Thread
import time
from urllib.request import urlopen
from urllib.error import HTTPError
from urllib.parse import urlencode
import unittest

import numpy as np

from scripts.run_readonly_robot_bridge import make_handler, encode_image
from wrist_grounding import WristGrounding, estimate_target_plane_range
from wrist_target_diagnostics import WristTargetDiagnostics


class WristGroundingTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        directory = Path(self.temp.name)
        model = Path('generated/v10_bimanual_stock_gravity.urdf')
        evidence = directory / 'synthetic.txt'
        evidence.write_text('Synthetic test only')
        self.review_path = directory / 'review.json'
        t_camera_tcp = np.eye(4)
        t_camera_tcp[:3, 3] = [.035, 0, .20]
        self.review = {
            'review_status': 'verified_current_mount', 'mount_id': 'synthetic',
            'camera_serial': 'fake', 'camera_frame': 'd435_color_optical_frame',
            'tcp_frame': 'openarm_right_hand_tcp', 'approach_axis_tcp': '+z',
            'urdf_sha256': hashlib.sha256(model.read_bytes()).hexdigest(),
            'validation_evidence': evidence.name,
            'validation_sha256': hashlib.sha256(evidence.read_bytes()).hexdigest(),
            'T_tcp_camera': np.linalg.inv(t_camera_tcp).tolist(),
        }
        self.review_path.write_text(json.dumps(self.review))
        self.model = model
        self.grounding = WristGrounding('fake', model, self.review_path, 'synthetic')
        self.rgb = np.zeros((480, 640, 3), dtype=np.uint8)
        self.depth = np.full((480, 640), .312, dtype=np.float32)
        self.now = time.time_ns()
        self.joints = {'stamp_ns': self.now - 5_000_000, 'received_unix_ns': self.now,
                       'position': [0.] * 7}
        self.meta = {
            'depth_from_color': {'z_row': [0, 0, 1], 'z_translation_m': .012},
            'received_unix_ns': self.now, 'color_timestamp_ms': self.now / 1e6,
            'depth_timestamp_ms': self.now / 1e6,
            'color_timestamp_domain': 'timestamp_domain.global_time',
            'depth_timestamp_domain': 'timestamp_domain.global_time',
            'intrinsics': {'width': 640, 'height': 480, 'model': 'distortion.inverse_brown_conrady',
                           'fx': 607., 'fy': 606., 'ppx': 325., 'ppy': 244., 'coeffs': [0.] * 5},
        }

    def evaluate(self):
        return self.grounding.evaluate(self.rgb, self.depth, self.meta, self.joints, self.now)[1]

    def test_projection_and_100mm_ray(self):
        result = self.evaluate()
        self.assertTrue(result['usable_for_action'], result['reasons'])
        self.assertAlmostEqual(result['approach_distance_m'], .1, places=6)
        self.assertAlmostEqual(result['projection_px']['origin'][0], 431.225)
        np.testing.assert_allclose(np.asarray(result['T_base_tcp'])[3], [0, 0, 0, 1])

    def test_target_plane_range_requires_observed_target(self):
        transform = np.linalg.inv(self.grounding.t_tcp_camera)
        origin, axis = transform[:3, 3], transform[:3, 2]
        mask = np.zeros(self.depth.shape, dtype=bool)
        mask[220:268, 380:413] = True
        result = estimate_target_plane_range(origin, axis, self.meta['intrinsics'],
                                             self.depth, self.meta['depth_from_color'], mask)
        self.assertAlmostEqual(result['target_plane_distance_m'], .1, places=6)
        self.assertFalse(result['approach_path_observed'])
        self.assertFalse(result['usable_for_action'])
        with self.assertRaisesRegex(ValueError, 'outside_selection'):
            estimate_target_plane_range(origin, axis, self.meta['intrinsics'],
                                        self.depth, self.meta['depth_from_color'],
                                        np.roll(mask, 60, axis=1))

    def test_coarse_box_refines_visible_red_plane(self):
        diagnostics = WristTargetDiagnostics(self.review_path)
        image = self.rgb.copy()
        image[215:275, 376:422] = [0, 0, 210]
        diagnostics.remember('scene', 10., self.depth, self.meta, state_paired=True,
                             rgb=image, base_tcp=np.eye(4))
        result = diagnostics.measure('scene', [360, 200, 440, 285], 10.1,
                                     selection_kind='bbox_px')
        self.assertAlmostEqual(result['target_plane_distance_m'], .1, places=6)
        self.assertFalse(result['target_identity_confirmed'])
        self.assertFalse(result['usable_for_action'])
        with self.assertRaisesRegex(ValueError, 'insufficient_red_surface_depth'):
            diagnostics.measure('scene', [20, 20, 90, 90], 10.1, selection_kind='bbox_px')

    def test_calibration_mount_mismatch(self):
        self.grounding = WristGrounding('fake', self.model, self.review_path, 'other')
        result = self.evaluate()
        self.assertIsNone(result['projection_px'])
        self.assertIsNone(result['approach_distance_m'])

    def test_tcp_out_of_frame(self):
        self.grounding.t_tcp_camera[0, 3] = 2.
        self.assertIn('tcp_or_axis_out_of_view', self.evaluate()['reasons'])

    def test_depth_hole(self):
        self.depth[:, 400:460] = 0
        result = self.evaluate()
        self.assertTrue(result['projection_valid'])
        self.assertFalse(result['usable_for_action'])
        self.assertIsNone(result['approach_distance_m'])

    def test_occluded_origin(self):
        self.depth[:] = .15
        self.assertIn('approach_origin_occluded_or_on_surface', self.evaluate()['reasons'])

    def test_depth_clock_skew(self):
        self.meta['depth_timestamp_ms'] -= 30
        self.assertIn('rgb_depth_timestamp_mismatch', self.evaluate()['reasons'])

    def test_joint_stale(self):
        self.joints['stamp_ns'] -= 300_000_000
        self.assertIn('joint_rgb_timestamp_mismatch', self.evaluate()['reasons'])

    def test_camera_clock_unverified(self):
        self.meta['color_timestamp_domain'] = 'timestamp_domain.hardware_clock'
        self.assertIn('rgb_capture_clock_unverified', self.evaluate()['reasons'])

    def test_http_preserves_legacy_rgb_and_joints(self):
        class Source:
            serial = 'fake'

            def joint_state(source):
                return self.joints

            def joint_at(source, _):
                return self.joints

            def fresh_frame(source):
                return (time.monotonic(), self.now, self.meta['color_timestamp_ms'],
                        self.meta['color_timestamp_domain'], self.rgb, self.depth, self.meta)

            def image(source, *, include_geometry=False):
                image = encode_image(source.serial, self.rgb, self.now, self.meta['color_timestamp_ms'],
                                     self.meta['color_timestamp_domain'])
                if include_geometry:
                    image['detections'] = [{'object_id': 'fixture'}]
                return image

        source = Source()
        diagnostics = WristTargetDiagnostics(self.review_path)
        with HTTPServer(('127.0.0.1', 0), make_handler(source, source, source, self.grounding, diagnostics)) as server:
            worker = Thread(target=server.serve_forever)
            worker.start()
            try:
                base = f'http://127.0.0.1:{server.server_port}'
                revision = None
                for path in ('/camera', '/observation', '/camera/global', '/observation/global',
                             '/observation/local_grounded'):
                    with urlopen(base + path, timeout=2) as response:
                        result = json.load(response)
                    if path == '/observation/local_grounded':
                        self.assertTrue(result['grounding']['usable_for_action'])
                        self.assertTrue(result['image']['rendered_grounding'])
                        revision = result['revision']
                    else:
                        self.assertNotIn('grounding', result)
                    if path == '/observation/global':
                        self.assertEqual(result['image']['camera_id'], 'd415')
                        self.assertEqual(result['detections'][0]['object_id'], 'fixture')
                with urlopen(base + '/observation/local_grounded?render=raw', timeout=2) as response:
                    raw = json.load(response)
                self.assertEqual(raw['revision'], revision)
                self.assertFalse(raw['image']['rendered_grounding'])
                url = base + '/diagnostics/local_target_plane?'
                polygon = json.dumps([[380, 220], [412, 220], [412, 267], [380, 267]])
                with urlopen(url + urlencode({'revision': revision, 'polygon_px': polygon}), timeout=2) as response:
                    answer = json.load(response)
                self.assertAlmostEqual(answer['target_plane_distance_m'], .1, places=6)
                self.assertEqual(answer['revision'], revision)
                self.assertFalse(answer['usable_for_action'])
                self.assertFalse(answer['approach_path_observed'])
                with self.assertRaises(HTTPError) as failure:
                    urlopen(url + urlencode({'revision': 'different', 'polygon_px': polygon}), timeout=2)
                self.assertEqual(failure.exception.code, 410)
            finally:
                server.shutdown()
                worker.join()
