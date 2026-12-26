import unittest
from rua_r06.monitoring import accept


class Monitoring(unittest.TestCase):
    def setUp(self):
        self.cmd=dict(xyz=[0,0,.1],quat=[1,0,0,0],watch_pixel=dict(pixel=[10,20],rgb=[0,0,255]))
        self.state=dict(legacy_transfer=False,sensor=True,continuous=True,closed=True,
                        facts=dict(empty=False,supported=False,opposed_recent=True))

    def test_sensor_has_no_count_or_first_transfer_gate(self):
        self.assertTrue(accept(self.cmd,**self.state))
        self.assertTrue(accept(self.cmd,**self.state))
        self.assertFalse(accept(dict(xyz=[0,0,.1],quat=[1,0,0,0]),**self.state))

    def test_legacy_scope_kept(self):
        self.state.update(sensor=False,legacy_transfer=True)
        self.assertTrue(accept(self.cmd,**self.state))

    def test_unknown_supported_or_empty_not_airborne_permission(self):
        for key,value in [('continuous',False),('closed',False),('sensor',False),
                          ('facts',dict(empty=False,supported=True,opposed_recent=True)),
                          ('facts',dict(empty=True,supported=False,opposed_recent=False)),
                          ('facts',None)]:
            with self.subTest(key=key,value=value),self.assertRaises(ValueError):
                accept(self.cmd,**dict(self.state,**{key:value}))

    def test_not_a_gripper_or_malformed_pixel(self):
        with self.assertRaises(ValueError):accept(dict(self.cmd,grip=-1),**self.state)
        self.cmd['watch_pixel']['pixel']=[384,0]
        with self.assertRaises(ValueError):accept(self.cmd,**self.state)
