from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace as NS
from unittest import TestCase
import numpy as np
from .jaw_descent import LowerRamp,MeasuredDescent,LEAD,OPEN,CLOSE,MAX_M_PER_MS
from .jaw_audit import check,verify


class JointSource(TestCase):
    def test_rate_and_position_when_retained_target_is_beyond_lead(self):
        q=np.r_[np.zeros(7),.0318]
        src=LowerRamp(q,CLOSE,LEAD,.001)
        drives=[src.step(q) for _ in range(500)]
        self.assertAlmostEqual(drives[0],CLOSE+MAX_M_PER_MS)
        self.assertAlmostEqual(drives[-1],q[-1]-LEAD)
        self.assertGreater(min(drives),CLOSE)
        q[7]=.026
        self.assertAlmostEqual(src.step(q),drives[-1]-MAX_M_PER_MS)
        for _ in range(500):src.step(q)
        self.assertAlmostEqual(src.previous,q[-1]-LEAD)
        for value in (np.nan,-1,.1):
            with self.assertRaises(ValueError):src.step(np.r_[q[:7],value])
        with self.assertRaises(ValueError):LowerRamp(q,CLOSE,LEAD,.002)

    def test_fixture(self):
        from .desktop import local_actor
        def build(f):
            return local_actor('samples','table_window','observed',f,workspace='coder')
        for scenario in ('short','long'):
            a,b=build('wait_'+scenario),build('ramp_'+scenario)
            self.assertTrue(issubclass(b.sim_class,MeasuredDescent))
            self.assertFalse(issubclass(a.sim_class,MeasuredDescent))
            self.assertEqual(a.setup(),b.setup())
            self.assertEqual(a.system,b.system)

    def test_single_scope_and_independent_trace(self):
        import json
        class Tick:
            fail=False
            def _integrate(self):
                self.d.time+=.001
                self.log.append((self.d.time,self.d.qpos.copy(),self.d.ctrl.copy()))
                if self.fail:raise ValueError('original_stop')
            def move(self,q,f,label):
                self.stages.append(dict(label=label,initial_time=self.d.time,slide_goal=f))
                for k in range(250):
                    self.d.ctrl[15]=f
                    self._integrate()
                self.stages[-1]['finished_time']=self.d.time
                return 123
        class Plant(MeasuredDescent,Tick):pass
        with TemporaryDirectory() as tmp:
            s=Plant()
            s.ops=[dict(tool='place_on_support')]
            s.stages=[]
            s.log=[]
            s.run=Path(tmp)
            s.d=NS(qpos=np.r_[np.zeros(16),.033],ctrl=np.r_[np.zeros(15),CLOSE],time=1.)
            s.m=NS(opt=NS(timestep=.001))
            s.move(None,CLOSE,'carry')
            self.assertEqual(s.d.ctrl[15],CLOSE)
            self.assertEqual(s.move(None,CLOSE,'lower'),123)
            self.assertAlmostEqual(s.d.ctrl[15],.033-LEAD)
            self.assertIsNone(s._lower_source)
            s.move(None,OPEN,'release')
            self.assertEqual(s.d.ctrl[15],OPEN)
            with (s.run/'stages.json').open('w') as f:json.dump(s.stages,f)
            t,q,c=map(np.array,zip(*s.log[9::10]))
            np.savez(s.run/'physics.npz',time=t,qpos=q,ctrl=c)
            self.assertEqual(verify(s.run)[0]['controls'],25)
            u=np.load(s.run/'lower-drive-1.npy')
            u[5,-1]=CLOSE
            with self.assertRaises(AssertionError):check(u,CLOSE)
            c[33,-1]=CLOSE
            np.savez(s.run/'physics.npz',time=t,qpos=q,ctrl=c)
            with self.assertRaises(AssertionError):verify(s.run)
            s.d.ctrl[15]=CLOSE
            s.fail=True
            with self.assertRaisesRegex(ValueError,'original_stop'):s.move(None,CLOSE,'lower')
            self.assertIsNone(s._lower_source)
            self.assertEqual(s.stages[-1]['slide_reference']['ticks'],1)
