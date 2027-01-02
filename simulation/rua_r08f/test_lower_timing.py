from types import SimpleNamespace as NS
from unittest import TestCase
from unittest.mock import Mock,patch
import numpy as np
from rua_r08m.free_sweep import default_body
from .lower_timing import offset_path,validate,CLOSE


class LowerOptions(TestCase):
    def setUp(self):
        m=default_body()
        self.a=m.actuator_ctrlrange[8:].mean(axis=1)
        self.a[-1]=CLOSE
        self.b=self.a.copy()
        self.b[:7]+=.02
        self.s=NS(m=m,locked=False,ops=[dict(tool='place_on_support')],lower_timing='checked',
                  planner=NS(check=Mock()),d=NS(ctrl=np.r_[np.zeros(8),self.a],qpos=np.zeros(18)))
        self.p=np.arange(1,101)/100
        self.meta=dict(source='ruckig',reference_ms=100)
        self.full=offset_path(m,self.p,self.meta,'full')

    def test_paths_retain_all_samples(self):
        for mode in ('full','half','wait'):
            p,r=offset_path(self.s.m,self.p,self.meta,mode)
            for k,off in enumerate(r['offset_ms']):
                np.testing.assert_array_equal(p[off:off+100,k],self.p)
                self.assertTrue((p[:off,k]==0).all() and (p[off+100:,k]==1).all())
            self.assertEqual(len(p),len(self.full[0]))

    def test_fallback_only_on_explicit_sweep_refusal(self):
        def run():
            with patch('rua_r08f.lower_timing.produce',return_value=(self.p,self.meta)):
                return validate(self.s,100,self.a,self.b,*self.full)
        self.s.planner.check.side_effect=[['blocked'],['blocked'],[]]
        u,r=run()
        self.assertEqual(r['descent'],'wait')
        self.assertEqual(len(u),len(self.full[0]))
        self.assertTrue((u[:r['extra_ms']]==self.a).all())
        self.assertEqual(r['prior_sweep_refusals'],['full','half'])
        np.testing.assert_array_equal(u[-1],self.b)
        np.testing.assert_array_equal(self.s.d.ctrl[8:],self.a)
        self.s.planner.check.side_effect=[['blocked']]*3
        with self.assertRaisesRegex(ValueError,'lower_command_collision'):run()
        self.s.planner.check.side_effect=RuntimeError('unexpected')
        with self.assertRaisesRegex(RuntimeError,'unexpected'):run()
        with patch('rua_r08f.lower_timing._commands',return_value=(u[:-1],None)):
            with self.assertRaisesRegex(ValueError,'length mismatch'):run()
        self.full[0][-2,2]=.1
        with self.assertRaisesRegex(ValueError,'changed lower timing'):run()
        self.s.locked=True
        with self.assertRaisesRegex(ValueError,'invalid lower origin'):run()
