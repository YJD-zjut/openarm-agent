import unittest,json,tempfile
from pathlib import Path
import numpy as np
from r04b_watchdog import observe,validate,receipt
from r04b_live import shift,Trial,CASES,CONTROLS
from r01_a11_guard import reserve,budget
from r03g2_test import fake
from r03g_test import START

class Watch(unittest.TestCase):
    def setUp(self):
        self.spec=dict(pixel=[10,20],rgb=[100,120,1])
    def test_sampling(self):
        a=np.zeros((384,384,3),dtype=np.uint8)
        a[20,10]=self.spec['rgb']
        a[10,20]=46
        self.assertFalse(observe(a,self.spec)['changed'])
        a[20,10,0]+=1
        self.assertTrue(observe(a,self.spec)['changed'])
        for p in [[1,384],[True,1],[-1,0],[1.0,0]]:
            self.assertRaises(ValueError,validate,dict(self.spec,pixel=p))
        self.assertEqual(len(CASES),8)
        self.assertFalse(set(CASES)&set(CONTROLS))
    def test_guard(self):
        x=fake()
        x.__class__=Trial
        x.spec=self.spec
        a=dict(frame='world',xyz_m=[0,0,.1],orientation=dict(quat_xyzw=START['quat']))
        t,c,n=x.prepare_motion('move',a,START)
        self.assertEqual(c['watch_pixel'],self.spec)
        self.assertEqual(n,reserve(c))
        self.assertRaises(ValueError,budget,375,81,c)
        self.assertRaises(ValueError,reserve,dict(c,until_support=True))
    def test_ack(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td);(p/'control').mkdir()
            b=dict(anchor=[0,0,0],quat=[1,0,0,0],step=83,rgb=[0,0,0],changed=True)
            r=dict(action='carry',cmd=dict(watch_pixel=self.spec),error='',
                   watch_result=dict(execution='e',start=81,end=86,brake=b),
                   end46=dict(eef=b['anchor'],quat=b['quat']))
            def save():(p/'control/audit.jsonl').write_text(json.dumps(r))
            save()
            self.assertEqual(receipt(p,'e',81,86)['brake'],b)
            self.assertRaises(ValueError,receipt,p,'old',81,86)
            r['end46']['eef']=[.01,0,0]
            save()
            self.assertRaises(ValueError,receipt,p,'e',81,86)
    def test_clock(self):
        from r04_clock import CueClock
        from unittest.mock import patch,Mock
        for case,expect in [('edge',[82]),('distractor',[82]),('stable',[]),('late',[]),('cue',[16]),('same',[])]:
            c=CueClock(None,case)
            c.start=81
            c.record=Mock()
            c.change=Mock()
            with patch('r02_clock.Clock.after'):
                for i in range(11,90):c.after(i,None,dict(time=.05*i),None,None)
            self.assertEqual([a.args[1] for a in c.record.call_args_list],expect)
