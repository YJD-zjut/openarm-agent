"""Frozen D20-D2 boundary regression. No solver or model."""
from types import SimpleNamespace
from unittest.mock import patch,Mock
import unittest
from r02_loop import trial

class Wait(unittest.TestCase):
    def test_boundary(self):
        for slot in (False,True):
            tick=[311]
            def current():
                return dict(steps=tick[0],locked=False,contact_checks=dict(empty=True),status='confirmed')
            def actor(cid,name,args):
                self.assertEqual(name,'maintain_pose')
                tick[0]+=args['steps']
                return dict(status='motion_completed',steps=tick[0])
            s=SimpleNamespace(arm=SimpleNamespace(run=None),current=current,actor=actor,actor_limit=370,
                              event=Mock(),unknown=False)
            with patch('r02_loop.ThreadPoolExecutor') as pool:
                pool.return_value.__enter__.return_value.submit.return_value.done.return_value=False
                def go():trial(s,'D1',prefix=lambda _:dict(status='motion_completed'),report_slot=slot)
                if not slot:
                    with self.assertRaisesRegex(TimeoutError,'reserve successor'):go()
                    self.assertEqual(tick[0],311)
                else:
                    go()
                    self.assertEqual(tick[0],370)
                    s.event.assert_called_once_with('truncated',turn=1,reason='no remaining physical wait')
