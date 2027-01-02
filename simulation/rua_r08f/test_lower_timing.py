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

    def test_servo_identity_and_contract(self):
        from .desktop import local_actor
        from .solve_capture import SolvePipe
        from .lower_timing import LowerTiming
        from .jaw_descent import MeasuredDescent
        for suffix in ('short','long'):
            def pilot(label):
                return local_actor('samples','table_window','observed',label+'_'+suffix,workspace='coder')
            old=pilot('ramp')
            new=pilot('servo')
            self.assertEqual(new.setup(),old.setup())
            self.assertEqual(new.system,old.system)
            self.assertTrue(issubclass(new.sim_class,LowerTiming))
            self.assertTrue(issubclass(new.sim_class,MeasuredDescent))
            self.assertIs(new.sim_class.solve_recorder,SolvePipe)
            self.assertFalse(hasattr(old.sim_class,'solve_recorder'))
            self.assertFalse(issubclass(old.sim_class,LowerTiming))

    def test_servo_match_and_tamper(self):
        from hashlib import sha256
        from .servo_audit import commands
        q=np.arange(70).reshape(10,7).astype(float)
        stops=np.repeat(q[-1:],450,axis=0)
        u=np.vstack((q,stops))
        t0=np.arange(len(u))*.001
        t1=t0[9::10]+.001
        actual=np.zeros((len(t1),16))
        actual[:,8:15]=u[9::10]
        ref=dict(source='offset_ruckig',descent='full',reference_ms=10,additional_sweep_nodes=12,
                 arm_reference_sha256=sha256(q.astype('<f8').tobytes()).hexdigest(),offset_ms=[0]*7)
        s=dict(q_goal=q[-1].tolist(),duration_ms=10,finished_time=.46)
        self.assertEqual(commands(s,ref,u,t0,t1,actual)['bound_controls'],46)
        actual[2,11]+=1
        with self.assertRaises(AssertionError):commands(s,ref,u,t0,t1,actual)
        actual[2,11]-=1
        u[3,1]+=1
        with self.assertRaises(AssertionError):commands(s,ref,u,t0,t1,actual)
