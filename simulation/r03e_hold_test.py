from unittest.mock import patch,Mock
import unittest
from r03e_hold import LandingAware,Place

class TestHold(unittest.TestCase):
    def test_lifecycle(self):
        s=object.__new__(LandingAware)
        s.event=Mock()
        s.variant='conditional'
        s.readonly=False
        s.diagnostic=None
        state=dict(eef=[.013,.0448,.0346],quat=[1,0,0,0],surface=0.,base_z=0.)
        last=dict(xyz=[.013,.0448,.095],quat=[1,0,0,0])
        def hold(ref):
            return s.prepare_motion('maintain_pose',dict(reference=ref,steps=12),state)[1]
        for status in ('not_started','partial','motion_completed','interrupted','unknown'):
            s.last_motion=last
            with patch.object(Place,'actor',return_value=dict(status=status)):
                s.actor('down','lower_until_support',{})
            if status=='not_started':
                self.assertIs(s.last_motion,last)
            else:
                with self.assertRaisesRegex(ValueError,'hold_reference_unavailable'):hold('last_target')
                self.assertIsNone(s.last_motion)
        self.assertEqual(hold('current_state')['xyz'],state['eef'])
        self.assertEqual(s.event.call_count,4)
        self.assertEqual(s.model_tools,s.model_tools)
