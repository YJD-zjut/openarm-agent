import unittest
from r03f_motion import describe,Feedback
from r03e_hold_test import TestHold

class TestFeedback(unittest.TestCase):
    def test_scopes(self):
        a=dict(xyz=[0,0,.05],quat=[1,0,0,0])
        b=dict(status='confirmed',steps=70,time=3.5,eef=[0,0,.051],quat=a['quat'],
               contact_checks=dict(supported=False))
        def make(status):
            return describe('lower_until_support',{},dict(steps=60,time=3),a,dict(status=status,body=b))
        self.assertEqual(make('motion_completed')['stop'],'pose_without_support')
        b['contact_checks']['supported']=True
        d=make('motion_completed')
        self.assertEqual(d['stop'],'contact_candidate')
        self.assertEqual(d['actual_steps'],10)
        self.assertAlmostEqual(d['target_minus_actual_world_m'][2],-.001)
        self.assertEqual(d['load_transfer'],'unknown')
        self.assertNotIn('end_step',make('unknown'))
        self.assertEqual(make('partial')['stop'],'partial')
    def test_valid(self):
        s=object.__new__(Feedback)
        s.last_motion=dict(xyz=[0,0,.1],quat=[1,0,0,0])
        state=dict(eef=[0,0,.08],quat=[1,0,0,0],surface=0.,base_z=0.)
        _,cmd,_=s.prepare_motion('maintain_pose',dict(reference='last_target',steps=5),state)
        self.assertEqual(cmd['xyz'],s.last_motion['xyz'])

class TestWire(unittest.TestCase):
    def test_metadata(self):
        from r03f_agent import prepare,OLD,RULE
        import json
        from pathlib import Path
        for i in range(1,22):
            wire=json.loads(Path('r03c_data/ES09',f'{i}.wire.refs').read_bytes())
            m=wire['messages']
            a,b=prepare(m,False),prepare(m,True)
            self.assertEqual(a[1:],b[1:-1])
            self.assertEqual(a[0]['content'],b[0]['content']+' '+b[-1]['content'])
            self.assertIn(RULE,b[0]['content'])
            self.assertNotIn(OLD,a[0]['content'])

class TestDamping(unittest.TestCase):
    def test_velocity(self):
        import numpy as np
        from types import SimpleNamespace
        from r03f_damping import corrected
        k=np.full(3,150.)
        c=SimpleNamespace(kp=k,kd=2*np.sqrt(k),input_max=np.ones(3),input_min=-np.ones(3),
                          output_max=np.full(3,.05),output_min=np.full(3,-.05))
        apply=lambda v:corrected(c,.05,np.array(v),np.zeros(3))
        np.testing.assert_array_equal(apply([0]*3),np.zeros(3))
        self.assertLess(apply([.1,0,0])[0],0)
        self.assertEqual(apply([-10,0,0])[0],.53)
        with self.assertRaises(ValueError):apply([np.nan,0,0])
        c.kd=k
        with self.assertRaises(ValueError):apply([0]*3)
