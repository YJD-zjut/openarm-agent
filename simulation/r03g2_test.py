import unittest,json
from unittest.mock import Mock,patch
from r03g2 import Session,fit
from r03g_test import START
from r01_a11 import PROMPT

def fake():
    s=Session.__new__(Session)
    s.variant='conditional'
    s.readonly=False
    s.saved={}
    s.snapshot=None
    s.source='self'
    s.event=Mock()
    s.log=Mock(inflight=False)
    s.seen=set()
    s.feedback=lambda cid,r:r
    s.history=[]
    return s

class Boundary(unittest.TestCase):
    def test_capacity(self):
        self.assertEqual([fit(n) for n in [28672,28673,32767]],[4096,4095,1])
        self.assertRaises(ValueError,fit,32768)
        s=fake()
        payload=dict(messages=[dict(role='system',content=PROMPT),dict(role='user',content='test')],tools=s.model_tools,max_tokens=4096)
        with patch('r03g2.count',return_value=28673):
            a,b=[s.prepare_context(payload,n) for n in (39999,40000)]
        self.assertEqual(a,b)
        self.assertEqual(a['max_tokens'],4095)
    def test_lower_preserves(self):
        s=fake()
        st=dict(START,contact_checks=dict(empty=False,opposed_recent=True,supported=False))
        a=dict(xyz_m=[0,0,.1])
        self.assertEqual(s.prepare_motion('lower_until_support',a,st)[1]['quat'],START['quat'])
        self.assertRaises(ValueError,s.prepare_motion,'lower_until_support',dict(a,xyz_m=[0,0,.3]),st)
    def test_progress(self):
        from r03g2_motion import progress
        def gap(x,w):return dict(target_minus_actual_world_m=[x,0,0],rotation_error_rad=w)
        self.assertTrue(progress({},gap(0,.16),gap(.001,.08)))
        self.assertTrue(progress({},gap(.01,.17),gap(.008,.08)))
        self.assertFalse(progress({},gap(.01,.17),gap(.012,.08)))
        self.assertFalse(progress({},gap(0,.16),gap(.004,.08)))
        self.assertFalse(progress({},gap(.01,.07),gap(.01,.07)))
    def test_historical_camera(self):
        s=fake()
        s.unknown=False
        s.diagnostic=None
        s.history=[dict(role='user',content=[dict(type='text',text='{"snapshot":{}}'),*[dict(type='image_url')]*2])]
        r=s.actor('v','recall',dict(index=0))
        self.assertTrue(r['historical'])
        self.assertTrue(s.extra['content'][0]['text'].startswith('Historical only.'))
        self.assertIsNone(s.snapshot)
    def test_long_hold_halts(self):
        s=fake()
        s.current=lambda:dict(START,steps=0)
        s.unknown=False
        s.actor=Mock(return_value=dict(status='unknown'))
        r=s.hold('h',dict(steps=70,reference='current_state'))
        self.assertEqual(r['status'],'unknown')
        self.assertEqual(s.actor.call_count,1)
        self.assertIsNone(s.held_reference)
