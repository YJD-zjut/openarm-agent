from unittest import TestCase
import numpy as np
from .axis_timing import profile,references,time_constants
from rua_r08m.free_sweep import default_body


class Timing(TestCase):
    def test_matched_does_not_accelerate(self):
        m=default_body()
        n=650
        got,meta=profile(m,n,'matched')
        slow,standard=profile(m,n,'uniform')
        cubic,_=profile(m,n,'original')
        self.assertEqual(len(got),len(slow))
        self.assertGreater(len(got),n)
        np.testing.assert_array_equal(standard['offset_ms'],np.zeros(7))
        self.assertEqual(min(meta['offset_ms']),0)
        for k,d in enumerate(meta['offset_ms']):
            np.testing.assert_array_equal(got[d:d+n,k],cubic[:,k])
            self.assertTrue((got[:d,k]==0).all() and (got[d+n:,k]==1).all())
        a=np.linspace(-.1,.9,7)
        x=references(a,-a,got)
        np.testing.assert_array_equal(x[-1],-a)
        self.assertTrue((abs(x)<=abs(a)).all())
        self.assertTrue((np.max(abs(np.diff(x,axis=0)),axis=0)<=
            np.max(abs(np.diff(references(a,-a,cubic),axis=0)),axis=0)+1e-15).all())

    def test_config(self):
        m=default_body()
        self.assertTrue(time_constants(m)[0]<time_constants(m)[-1])
        for n,k in ((0,'matched'),(10,'other')):
            with self.assertRaises(ValueError):
                profile(m,n,k)
        with self.assertRaises(ValueError):
            references(np.ones(6),np.zeros(7),np.ones((1,7)))
        with self.assertRaises(ValueError):
            references(np.ones(7),np.zeros(7),np.full((1,7),np.nan))

    def test_extra_sweep_is_mandatory_and_nonmutating(self):
        from types import SimpleNamespace as NS
        from unittest.mock import Mock
        from .axis_timing import swept_commands
        m=default_body()
        a=np.mean(m.actuator_ctrlrange[8:],axis=1)
        a[-1]=.044
        b=a.copy()
        b[0]+=.01
        p=NS(allowed=None,payload=None,check=Mock(return_value=[]))
        s=NS(m=m,d=NS(ctrl=np.r_[np.zeros(8),a],qpos=np.zeros(18)),locked=False,
             timing_mode='matched',planner=p)
        arg=profile(m,650,s.timing_mode)
        cmd,rec=swept_commands(s,'withdraw_vertical',650,a,b,*arg)
        self.assertEqual(rec['additional_sweep_nodes'],len(cmd)+2)
        d,path=p.check.call_args.args
        self.assertIs(d,s.d)
        np.testing.assert_array_equal(d.ctrl[8:],a)
        np.testing.assert_array_equal(path[0],d.qpos[9:16])
        np.testing.assert_array_equal(path[1],a[:7])
        np.testing.assert_array_equal(path[2:],cmd[:,:7])
        np.testing.assert_array_equal(cmd[-1],b)
        p.check.return_value=['collision']
        with self.assertRaisesRegex(ValueError,'collision'):
            swept_commands(s,'withdraw_vertical',650,a,b,*arg)
        p.allowed='x'
        with self.assertRaisesRegex(ValueError,'state'):
            swept_commands(s,'withdraw_vertical',650,a,b,*arg)
        p.allowed=None
        with self.assertRaisesRegex(ValueError,'state'):
            swept_commands(s,'close',650,a,b,*arg)
        arg[0][1,1]=.98
        with self.assertRaisesRegex(ValueError,'profile'):
            swept_commands(s,'withdraw_vertical',650,a,b,*arg)
