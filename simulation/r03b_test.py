import unittest
from unittest.mock import Mock
import numpy as np
from r03b import Bound,CAMS

class Test(unittest.TestCase):
    def test_dependencies(self):
        s=object.__new__(Bound)
        x=dict(id='a',locked=False,status='confirmed',time=.5)
        s.snapshot=dict(state_id='a',snapshot_id='2')
        s.arm=Mock(data={k:np.ones(2) for k in ['arm_q','jaw']+[c+t for c in CAMS for t in ('','_z','_T','_K')]})
        s.event=Mock()
        s.bindings={}
        s.bind_plan('p',x)
        rec=dict(ref='p',state='a',args=dict(frame='world'))
        self.assertTrue(s.check_binding(rec,x,False))
        for k,v in [('id','b'),('time',.6),('locked',True),('status','unknown')]:
            self.assertFalse(s.check_binding(rec,dict(x,**{k:v}),False))
        for v in s.arm.data.values():
            v[0]=2
            self.assertFalse(s.check_binding(rec,x,True))
            v[0]=1
        rec['args']['frame']='snapshot_tcp'
        self.assertFalse(s.check_binding(rec,x,False))

    def test_lock(self):
        for status in ['unknown','interrupted']:
            s=object.__new__(Bound)
            s.log=Mock(inflight=False)
            s.source='self'
            s.seen=set()
            s.unknown=status=='unknown'
            s.isolate(dict(status=status,execution='e'))
            self.assertEqual(s.actor('x','move',{})['status'],'not_started')
            self.assertTrue(s.readonly)
            self.assertEqual(s.actor('y','last_receipt',{})['record']['receipt']['status'],status)
            with self.assertRaises(RuntimeError):s.actor('y','last_receipt',{})

class History(unittest.TestCase):
    def test_repeat(self):
        from r03b_keep import retained,effects
        import json
        from pathlib import Path
        def messages(n):
            return json.loads(Path(f'r03b_data/plan4102/{n}.wire.refs').read_text())['messages']
        h=messages(11)
        self.assertNotIn('origin_native',h[2]['content'])
        v=retained([{},{}]+messages(10)[-1:]+h[-1:])
        self.assertEqual(len(v),2)
        self.assertEqual({x['status'] for x in effects()},{'motion_completed','interrupted'})
