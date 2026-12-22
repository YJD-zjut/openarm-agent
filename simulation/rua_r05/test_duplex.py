import tempfile,unittest
from pathlib import Path
from threading import Event
from rua_r05.duplex import review,DuplexSession

class Delegation(unittest.TestCase):
    def test_no_new_frame_does_not_call_model_or_invent_evidence(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);done=Event();done.set()
            r=review(p,p/'review',10,'Is target visible?',done)
            self.assertEqual(r['status'],'no_new_capture')
            self.assertFalse((p/'review'/'1.wire').exists())
    def test_scheduling_and_empty_catalogue_do_not_dispatch(self):
        s=object.__new__(DuplexSession)
        s.seen=set();s.source='autonomous';s.diagnostic=False;s.unknown=True
        s.event=lambda *a,**kw:None
        r=s.actor('a','schedule_review',{'question':'Is the target still visible?'})
        self.assertTrue(r['scheduled'])
        self.assertTrue(s.unknown)
        self.assertEqual(s.actor('b','read_review',{})['reviews'],{})
        self.assertFalse(hasattr(s,'review_pool'))
