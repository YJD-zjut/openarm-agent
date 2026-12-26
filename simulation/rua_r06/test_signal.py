from unittest.mock import patch
import unittest
from rua_r06.signal import SignalClock


class Signal(unittest.TestCase):
    def test_cmd_phase(self):
        for kind,step in [('cue',15),('late',20),('other',15)]:
            clock=SignalClock(None,kind)
            with patch('rua_r06.signal.CueClock.change') as change,patch.object(clock,'record'),patch('rua_r06.signal.SensorClock.after'):
                clock.begin_action(10,'move')
                clock.after(11,None,{},None,None)
                clock.begin_action(14,'close')
                for i in range(15,23):
                    clock.after(i,None,dict(time=i/20),None,None)
                    self.assertEqual(change.call_count,int(i>=step))
                change.assert_called_once_with(None,'other' if kind=='other' else 'cue')

    def test_every_phase(self):
        for start in range(10,15):
            clock=SignalClock(None,'late')
            clock.begin_action(start,'close')
            with patch('rua_r06.signal.CueClock.change') as change,patch.object(clock,'record'),patch('rua_r06.signal.SensorClock.after'):
                for i in range(start+1,22):
                    clock.after(i,None,dict(time=i/20),None,None)
                    self.assertEqual(change.call_count,int(i>=20))

    def test_worker_binding(self):
        import json,tempfile
        from pathlib import Path
        from types import SimpleNamespace
        from r03re_window import check_worker,DIRECTED
        with tempfile.TemporaryDirectory() as folder:
            arm=SimpleNamespace(run=Path(folder),isolated_r01=True,window46=True)
            meta=dict(sensor_period_steps=5,open_steps=True,ignore_done=True,directed_empty=True)
            for kind in ('cue','late','other','aircue','airother','steady',None):
                arm.worker_flags=(('--r06-'+kind) if kind else DIRECTED,)
                for claim in ('cue','late','other','aircue','airother','steady',None):
                    (arm.run/'re_window.json').write_text(json.dumps(dict(meta,signal=claim)))
                    if claim==kind:check_worker(arm)
                    else:
                        with self.assertRaises(ValueError):check_worker(arm)


class TransferProfile(unittest.TestCase):
    def test_trigger_is_first_carry_not_close(self):
        clock=SignalClock(None,'transfer')
        clock.begin_action(20,'close')
        self.assertIsNone(clock.anchor)
        clock.begin_action(32,'carry')
        self.assertEqual(clock.anchor,32)
        with patch('rua_r06.signal.CueClock.change') as change,patch.object(clock,'record'),patch('rua_r06.signal.SensorClock.after'):
            clock.after(33,None,dict(time=1.65),None,None)
            change.assert_called_once_with(None,'cue')
            clock.begin_action(40,'carry')
            clock.after(41,None,dict(time=2.05),None,None)
            self.assertEqual(change.call_count,1)


class AirborneProfile(unittest.TestCase):
    def test_renderer_only_after_airborne_translation_independent_of_monitor(self):
        air=dict(empty=False,supported=False,opposed_recent=True)
        for case,expected in [('aircue','cue'),('airother','other')]:
            for watch in ({},dict(watch_pixel=dict(pixel=[32,50],rgb=[0,0,225]))):
                clock=SignalClock(None,case)
                move=dict(xyz=[0,0,0],quat=[0,0,0,1],**watch)
                for bad in (None,dict(air,empty=True),dict(air,supported=True),dict(air,opposed_recent=False)):
                    clock.begin_action(12,'carry',cmd=move,facts=bad)
                clock.begin_action(13,'close',cmd=move,facts=air)
                clock.begin_action(14,'carry',cmd=dict(maintain=True),facts=air)
                self.assertIsNone(clock.anchor)
                clock.begin_action(15,'carry',cmd=move,facts=air)
                with patch('rua_r06.signal.CueClock.change') as change,patch.object(clock,'record'),patch('rua_r06.signal.SensorClock.after'):
                    clock.after(16,None,dict(time=.8),None,None)
                    clock.begin_action(17,'carry',cmd=move,facts=air)
                    clock.after(18,None,dict(time=.9),None,None)
                    change.assert_called_once_with(None,expected)
                    self.assertEqual(clock.anchor,15)

    def test_offline_uses_prior_receipt_not_later_outcome(self):
        from rua_r06.air_window import opportunities
        a=dict(receipt=dict(execution='a'),end=40)
        b=dict(receipt=dict(execution='b'),start=40,end=52,action='carry',cmd=dict(xyz=[],quat=[]))
        state=dict(status='confirmed',steps=40,contact_checks=dict(empty=False,supported=False,opposed_recent=True))
        event=dict(kind='receipt',result=dict(execution='a',body=state))
        self.assertEqual(list(opportunities([a,b],[event]))[0]['execution'],'b')
        for bad in (dict(steps=39),dict(status='unknown'),dict(contact_checks=None)):
            self.assertEqual(list(opportunities([a,b],[dict(event,result=dict(execution='a',body=dict(state,**bad)))])),[])
