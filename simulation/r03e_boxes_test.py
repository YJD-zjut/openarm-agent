import unittest
from r03e_boxes import ROOT,config,initial,verify,adapt
import numpy as np

class Fixture(unittest.TestCase):
    def test_scope(self):
        p=ROOT/'states.npy'
        row=np.load(p,allow_pickle=False)[0]
        for k in ('E02','E05'):
            cfg=config(k)
            self.assertEqual(verify(cfg,p,0,True,375),k)
            for bad in [dict(cfg,initial=1),dict(cfg,r03e_boxes='E06'),dict(cfg,debug=True)]:
                with self.assertRaises(ValueError):verify(bad,p,0,True,375)
            with self.assertRaises(ValueError):adapt('<bad/>',k)
            a=initial(k,row)
            self.assertTrue(np.array_equal(a[31:],row[31:]))
            self.assertTrue(np.array_equal(a[:10],row[:10]))
            self.assertTrue(np.array_equal(a[17:24],row[17:24]))
            self.assertFalse(np.array_equal(a[10:17],row[10:17]))
