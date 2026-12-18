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
