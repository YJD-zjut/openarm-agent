import unittest
from unittest.mock import patch
from r03d_layout import ROOT,config,verify,files
import numpy as np

class Layout(unittest.TestCase):
    def test_identity(self):
        rows=[]
        for k in (5100,5101):
            path=ROOT/str(k)/'states.npy'
            verify(path,config(k),0,True,375)
            for args in [(config(k),1,True,375),(config(k),0,False,375),(config(k),0,True,376),
                         (config(10201-k),0,True,375),({},0,True,375)]:
                with self.assertRaises(ValueError):verify(path,*args)
            wrong=files(k)
            wrong['states.npy']=b'bad'
            with patch('r03d_layout.files',return_value=wrong),self.assertRaises(ValueError):
                verify(path,config(k),0,True,375)
            rows.append(np.load(path,allow_pickle=False))
        self.assertFalse(np.array_equal(*rows))
