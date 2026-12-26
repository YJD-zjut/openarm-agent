import unittest
from r03g2 import tools_for
from r01_short import tool
from r01_a11_guard import reserve


class ReleaseDescription(unittest.TestCase):
    def test_text_matches_separate_control_and_permission_axes(self):
        f=tools_for([tool('gripper','Jaw operation.',dict(command=dict(type='string')),['command'])])[0]['function']
        self.assertNotIn('Supported open only.',f['description'])
        self.assertIn('either continuity mode',f['description'])
        self.assertIn('confirmed table support at dispatch',f['description'])
        self.assertIn('mutually exclusive with release_control',f['description'])
        self.assertNotIn('Supported open may request stabilize_release',f['description'])
        for mode in ('hand_or_table','supported_open'):
            self.assertEqual(reserve(dict(grip=-1,drive_steps=14,release_control='zero_increment',release_continuity=mode)),14)
        with self.assertRaises(ValueError):reserve(dict(grip=-1,release_continuity='supported_open'))
        with self.assertRaises(ValueError):reserve(dict(grip=1,release_control='zero_increment'))
