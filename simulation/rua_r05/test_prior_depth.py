import unittest
import numpy as np
from unittest.mock import patch
from types import SimpleNamespace
from rua_r05.prior_depth import PriorDepth


class Base:
    def capture(self):
        return dict(snapshot_id=self.snapshot['snapshot_id'],body=dict(steps=self.step))

    def predict_path(self,*args):
        return dict(joints=[[1]],peak={'palm':0})


class Probe(PriorDepth,Base):
    pass


class TestPrevious(unittest.TestCase):
    @patch('rua_r05.prior_depth.packet',side_effect=lambda data: data.copy())
    @patch('rua_r05.prior_depth.compare',return_value={'peak':{'palm':23}})
    def test_bound_and_separate(self,compare,packet):
        p=Probe()
        p.arm=SimpleNamespace(data={})
        for i in range(3):
            p.snapshot=dict(snapshot_id=str(i))
            p.step=i
            p.arm.data['n']=np.array(i)
            p.capture()
            result=p.predict_path('x',p.arm.data,None,None)
            self.assertEqual(result['peak'],{'palm':0})
            if i:
                self.assertEqual(result['prior_depth']['snapshot'],str(i-1))
                self.assertEqual(compare.call_args.args[1],{'n':np.array(i-1)})
                self.assertEqual(result['prior_depth']['peak']['palm'],23)
            else:
                self.assertNotIn('prior_depth',result)
        p.snapshot=None
        self.assertNotIn('prior_depth',p.predict_path('x',{},None,None))
        self.assertEqual(compare.call_count,2)

    @patch('rua_r05.prior_depth.packet',side_effect=lambda data: data.copy())
    @patch('rua_r05.prior_depth.compare',return_value={'peak':{'palm':23}})
    def test_repeats_do_not_displace_distinct_view(self,compare,packet):
        p=Probe()
        p.arm=SimpleNamespace(data={})
        for i,x in enumerate([0,0,1,1]):
            p.snapshot=dict(snapshot_id=str(i))
            p.step=i
            p.arm.data['depth']=np.array(x)
            p.capture()
            result=p.predict_path('x',p.arm.data,None,None)
            self.assertEqual('repeated_view' in result, i in (1,3))
            if i<2:
                self.assertNotIn('prior_depth',result)
            else:
                self.assertEqual(result['prior_depth']['snapshot'],'1')
        self.assertEqual(compare.call_count,2)
