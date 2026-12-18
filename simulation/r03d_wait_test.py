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

    def test_original_pair(self):
        import json,copy
        from pathlib import Path
        from r02_live import reads_or_single,validate_batch
        c=json.loads(Path('r03c_data/D24-D1/1.response').read_bytes())['choices'][0]
        with self.assertRaisesRegex(ValueError,'unsafe concurrent'):validate_batch(c,{})
        self.assertEqual([x[1] for x in reads_or_single(c)],['observe','read_body_state'])
        for op in ('move','gripper','observe','duplicate','arguments','incomplete'):
            q=copy.deepcopy(c)
            first,last=q['message']['tool_calls']
            if op=='duplicate':last['id']=first['id']
            elif op=='arguments':last['function']['arguments']='{"x":0}'
            elif op=='incomplete':q['finish_reason']='length'
            else:last['function']['name']=op
            with self.assertRaises(ValueError):reads_or_single(q)
