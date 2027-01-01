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
