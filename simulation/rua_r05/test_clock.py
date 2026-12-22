import unittest
from unittest.mock import patch
from rua_r05.clock import SensorClock

class Sampling(unittest.TestCase):
    def test_publication_profile_has_no_action_or_intervention(self):
        c=SensorClock(None,5)
        def prior(self,count,*a):
            self.previous=([0,0,0],count*.05)
        with patch('r02_clock.Clock.after',prior):
            c.after(1,None,None,None,None)
            self.assertEqual(c.capture_step,-1)
            c.after(5,None,None,None,None)
            self.assertEqual(c.capture_step,5)
            c.after(6,None,None,None,None)
            self.assertEqual(c.capture_step,-1)
        self.assertEqual(c.packet_name(5),'r05-frame-5.npz')
        self.assertFalse(hasattr(c,'change'))
        self.assertEqual(c.mode,'D2')
    def test_invalid_profile(self):
        for x in (0,-1,True,1.5):
            with self.assertRaises(ValueError):SensorClock(None,x)
    def test_worker_receipt_is_specific_to_sensor_profile(self):
        import json,tempfile
        from pathlib import Path
        from types import SimpleNamespace
        from r03re_window import check_worker,SENSOR
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)
            a=SimpleNamespace(run=p,worker_flags=(SENSOR,),isolated_r01=True,window46=True)
            x=dict(open_steps=True,ignore_done=True,sensor_period_steps=5)
            (p/'re_window.json').write_text(json.dumps(x))
            check_worker(a)
            x['sensor_period_steps']=None
            (p/'re_window.json').write_text(json.dumps(x))
            with self.assertRaises(ValueError):check_worker(a)
    def test_sensor_catalogue_is_historical_and_unknown_safe(self):
        import tempfile
        from pathlib import Path
        from types import SimpleNamespace
        from rua_r05.sensors import SensorSession
        with tempfile.TemporaryDirectory() as d:
            s=object.__new__(SensorSession)
            s.diagnostic=False;s.seen=set();s.source='autonomous';s.unknown=True
            s.arm=SimpleNamespace(run=Path(d));s.event=lambda *args,**kw:None
            (s.arm.run/'r05-frame-15.npz').touch()
            (s.arm.run/'r05-frame-20.npz').touch()
            self.assertEqual(s.actor('a','sensor_history',{})['steps'],[15,20])
            self.assertTrue(s.unknown)
            r=s.actor('b','sensor_history',{'step':True})
            self.assertEqual(r['status'],'not_started')
            self.assertTrue(s.unknown)

    def test_history_marker_is_not_selected_as_current_observation(self):
        from r03_context import shrink
        def image(text):
            return dict(role='user',content=[dict(type='text',text=text),
                 dict(type='image_url',image_url=dict(url='first')),
                 dict(type='image_url',image_url=dict(url='second'))])
        current=image('{"snapshot":{"snapshot_id":"current"}}')
        historical=image('Historical only. Sensor capture; no action snapshot. {}')
        messages=[dict(role='system',content='system'),dict(role='user',content='task'),
                  current,dict(role='assistant',content='read'),
                  historical,dict(role='assistant',content='continue')]
        out=shrink(messages)
        self.assertIn(current,out)
        self.assertNotIn(historical,out)

class Pacing(unittest.TestCase):
    def test_pause_does_not_buy_simulated_steps(self):
        from unittest.mock import patch
        import numpy as np
        import tempfile
        from pathlib import Path
        import json
        with tempfile.TemporaryDirectory() as d, patch('r02_clock.time.monotonic_ns',return_value=10**10), patch('r02_clock.time.sleep') as sleep:
            c=SensorClock(Path(d))
            c.origin=(0.,0)
            c.previous=('preserve',1)
            c.begin_command(20,1.,'cmd')
            c.before(20,1.,np.zeros(7))
            c.before(21,1.05,np.zeros(7))
            self.assertEqual(c.previous,('preserve',1))
            self.assertEqual(c.origin,(1.,10**10))
            self.assertAlmostEqual(sleep.call_args.args[0],.05)
            rows=list(map(json.loads,(Path(d)/'clock.jsonl').read_text().splitlines()))
            self.assertEqual(rows[0]['execution'],'cmd')
            self.assertEqual(rows[-1]['due_ns'],10050000000)
