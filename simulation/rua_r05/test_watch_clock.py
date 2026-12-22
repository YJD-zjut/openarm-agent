"""H08 timing and provenance regression using the frozen R04S248 archive."""
import json
import unittest
from pathlib import Path
from rua_r05.watch_clock import timeline, one


class Clock(unittest.TestCase):
    def setUp(self):
        root=Path('r03c_data/R04S248')
        self.events=list(map(json.loads,one(root.glob('?'*32+'.jsonl')).read_bytes().splitlines()))
        self.clock=list(map(json.loads,(root/'clock.jsonl').read_bytes().splitlines()))
        self.packets={n:json.loads((root/f'candidate-{n}.json').read_bytes()) for n in range(1,5)}

    def run_clock(self):
        return timeline(self.events,self.clock,self.packets)

    def test_pre_end_read_not_pre_end_dispatch(self):
        result=self.run_clock()
        _,watch,repeat,last=result['requests']
        t=watch['during_transfer']
        self.assertTrue(t['capture'] and t['received'])
        self.assertFalse(t['send'] or t['ready'] or t['consume'])
        self.assertFalse(watch['after_render_edit'])
        self.assertTrue(repeat['after_render_edit'])
        self.assertIsNone(repeat['during_transfer']['capture'])
        self.assertEqual(last['consumed']['action'],'shift')

    def test_mismatched_consume(self):
        self.packets[2]['wire']='wrong'
        self.assertRaises(ValueError,self.run_clock)

    def test_cross_segment(self):
        one(r for r in self.clock if r['kind']=='transfer_end')['execution']='wrong'
        self.assertRaises(ValueError,self.run_clock)

    def test_duplicate_consume(self):
        self.events.insert(-1,next(e for e in self.events if e['kind']=='consume_revision'))
        self.assertRaises(ValueError,self.run_clock)

class Delegation(unittest.TestCase):
    def test_watch_frame_and_revoke(self):
        import tempfile,numpy as np
        from r04b_watchdog import observe
        from rua_r05.watch_clock import watch_trace
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            img=np.zeros((384,384,3),np.uint8)
            img[3,4]=[8,9,7]
            spec=dict(pixel=[4,3],rgb=[8,9,6])
            np.savez(root/'frame-83.npz',step=83,capture_ns=8,agentview=img)
            signal=observe(img,spec)
            a=dict(step=82,execution='x')
            b=dict(step=85,ns=11,brake=dict(step=83,**signal))
            clock=[dict(kind='watch_sample',step=83,ns=9,execution='x',**signal),
                   dict(kind='revoke',step=83,ns=10,execution='x',brake=b['brake'])]
            self.assertEqual(len(watch_trace(root,clock,a,b,spec)),1)
            self.assertRaises(ValueError,watch_trace,root,clock,a,b,None)
            self.assertRaises(ValueError,watch_trace,root,clock[:1],a,b,spec)
            clock[0]['rgb']=[8,9,6]
            self.assertRaises(ValueError,watch_trace,root,clock,a,b,spec)
