import unittest
from unittest.mock import patch
from types import SimpleNamespace as NS
import numpy as np
from rua_r06.signal import SignalClock
from rua_r07cm.gallery import frames,step_range,HistoryGallery
from pathlib import Path
from tempfile import TemporaryDirectory


class TestHistory(unittest.TestCase):
    def test_phase(self):
        for start in range(10,15):
            clock=SignalClock(None,'airflash')
            color=np.array([[.03,.1,.9,1.]])
            sim=NS(model=NS(geom_rgba=color,geom_bodyid=np.array([1]),body_name2id=lambda _:1))
            base=color.copy()
            clock.begin_action(start,'carry',cmd={'xyz':[], 'quat':[]},facts={'empty':False,'supported':False,'opposed_recent':True})
            self.assertEqual(clock.anchor,start)
            samples=[]
            with patch.object(clock,'record'),patch('rua_r06.signal.SensorClock.after'):
                for count in range(start+1,start+17):
                    if not count%5:samples.append(float(color[0,0]))
                    clock.after(count,None,dict(time=count/20),None,sim)
            self.assertEqual(samples.count(1.),1)
            np.testing.assert_array_equal(color,base)
    def test_identity(self):
        with TemporaryDirectory() as d:
            p=Path(d)/'r05-frame-15.npz'
            args={'overview':'agentview'}
            for st in (16,15):
                np.savez(p,step=st,time=.75,capture_ns=1,agentview=np.zeros((5,5,3),np.uint8))
                if st==16:
                    with self.assertRaises(ValueError):frames(d,args)
                else:
                    grid,sources,png=frames(d,args)
                    self.assertIsNone(sources[0]['producer'])
                    self.assertEqual(grid['steps'],[15])
                    with self.assertRaises(ValueError):frames(d,dict(args,step=15))
    def test_missing(self):
        with TemporaryDirectory() as d:
            with self.assertRaises(ValueError):frames(d,dict(overview='agentview'))
