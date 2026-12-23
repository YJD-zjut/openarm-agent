import tempfile,unittest
from pathlib import Path
from threading import Event
from rua_r05.duplex import review,DuplexSession

class Delegation(unittest.TestCase):
    def isolated(self):
        s=object.__new__(DuplexSession)
        s.seen=set();s.source='autonomous';s.diagnostic={'physical_stop':'not established'}
        s.unknown=s.readonly=True;s.snapshot=None
        s.event=lambda *a,**kw:None
        return s

    def test_isolated_existing_review_returns_without_reconciliation_or_new_job(self):
        from concurrent.futures import Future
        s=self.isolated();ready=Future();pending=Future()
        result=dict(status='completed',text='historical advice, not current evidence')
        ready.set_result(result);s.review_jobs={'ready':ready,'pending':pending}
        self.assertEqual(s.actor('a','read_review',{})['reviews'],{'ready':'ready','pending':'pending'})
        self.assertEqual(s.actor('b','read_review',{'reference':'ready'})['review'],result)
        self.assertEqual(s.actor('c','read_review',{'reference':'pending'})['review'],{'status':'pending'})
        self.assertFalse(s.actor('d','read_review',{'reference':'missing'})['dispatched'])
        self.assertTrue(s.unknown and s.readonly);self.assertIsNone(s.snapshot)
        self.assertFalse(hasattr(s,'review_pool'))
        with self.assertRaises(ValueError):s.actor('a','read_review',{})

    def test_isolated_tool_exposes_read_but_not_new_schedule(self):
        from unittest.mock import PropertyMock,patch
        from rua_r05.sensors import SensorSession
        s=self.isolated()
        with patch.object(SensorSession,'model_tools',new_callable=PropertyMock,return_value=[]):
            self.assertEqual([x['function']['name'] for x in s.model_tools],['read_review'])
        with patch.object(SensorSession,'actor',return_value={'status':'not_started'}) as parent:
            self.assertEqual(s.actor('blocked','schedule_review',{'question':'new inference'})['status'],'not_started')
            parent.assert_called_once()
        self.assertFalse(hasattr(s,'pending_review') or hasattr(s,'review_pool'))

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
