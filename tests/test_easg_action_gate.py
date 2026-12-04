import unittest

import numpy as np

from src.skills.easg_action_gate import preview_easg_action


class EASGActionGateTest(unittest.TestCase):
    def setUp(self):
        self.observation = {
            'extrinsic_status': 'verified_current_mount', 'usable_for_action': True,
            'approach_path_observed': True, 'approach_path_clear': True,
            'received_unix_ns': 900, 'revision': 'synthetic-1',
            'target_plane_distance_mm': 100., 'base_frame': 'openarm_body_link0',
            'clearance_checked_delta_tcp_m': [0., 0., .005],
            'T_base_tcp': [[0., 0., 1., .2], [0., 1., 0., -.1],
                           [-1., 0., 0., .4], [0., 0., 0., 1.]],
        }
        self.proposal = {'next_skill': 'approach', 'expected_revision': 'synthetic-1',
                         'delta_tcp_m': [0., 0., .005], 'du_sign': 1, 'dv_sign': 1}

    def preview(self):
        return preview_easg_action(self.proposal, self.observation, now_ns=1000,
                                   max_age_ns=200, max_step_m=.01)

    def test_synthetic_tcp_z_maps_to_base_positive_x(self):
        outcome = self.preview()
        self.assertEqual(outcome['status'], 'goal_preview')
        np.testing.assert_allclose(outcome['goal']['position_m'], [.205, -.1, .4])
        np.testing.assert_allclose(outcome['goal']['orientation_xyzw'],
                                   [0, np.sqrt(.5), 0, np.sqrt(.5)])

    def test_observation_only_does_not_generate_goal(self):
        self.proposal['next_skill'] = 'observe'
        self.assertEqual(self.preview(), {'status': 'observe', 'goal': None, 'reasons': []})

    def test_unverified_or_unobserved_geometry_blocks_approach(self):
        self.observation.update(extrinsic_status='candidate_not_enabled',
                                approach_path_observed=False, usable_for_action=False)
        outcome = self.preview()
        self.assertIsNone(outcome['goal'])
        self.assertIn('extrinsic_unverified', outcome['reasons'])
        self.assertIn('approach_clearance_unconfirmed', outcome['reasons'])

    def test_revision_and_time_are_checked(self):
        self.observation['received_unix_ns'] = 700
        self.proposal['expected_revision'] = 'other'
        self.assertEqual(self.preview()['reasons'],
                         ['observation_missing_or_stale', 'observation_revision_mismatch'])

    def test_clearance_applies_to_the_same_increment(self):
        self.proposal['delta_tcp_m'] = [0., 0., .006]
        self.assertEqual(self.preview()['reasons'], ['clearance_for_different_increment'])

    def test_pose_must_be_rigid(self):
        self.observation['T_base_tcp'][0][2] = -1.
        self.assertEqual(self.preview()['reasons'], ['invalid_current_tcp_pose'])


if __name__ == '__main__':
    unittest.main()
