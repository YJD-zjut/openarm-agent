import unittest
from r04b_support import check
from r04b_tasks import Tasks
from r03g2_test import fake
from unittest.mock import patch
from types import SimpleNamespace

class Phases(unittest.TestCase):
    def test_clock(self):
        opt=dict(release_continuity='supported_open')
        for p in [None,dict(sim_s=1,dispatch_table=False),dict(sim_s=0,dispatch_table=True)]:
            self.assertRaises(ValueError,check,opt,p,1)
        check(opt,dict(sim_s=1,dispatch_table=True),1)
        check({},None,1)
    def test_guard(self):
        s=fake()
        s.__class__=Tasks
        s.arm=SimpleNamespace(run=None)
        s.prefix46=['test']
        cmd=dict(command='open',release_control='zero_increment',release_continuity='supported_open')
        with patch('r01_d046.check_prefix',return_value=[dict(table_phases=dict(sim_s=1,terminal_position=True,dispatch_table=False))]):
            self.assertRaisesRegex(ValueError,'dispatch table',s.prepare_motion,'gripper',cmd,dict(time=1))
