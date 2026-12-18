"""Regression against unchanged receipts. Separate physical success from eligibility."""
import json,unittest
from r03f_loaded import deliver
from r03f_evidence import root
from r03e_recheck import check
from r03d_place_score import score
from r03f_score import measure

class Epoch(unittest.TestCase):
    def current(self):
        return dict(locked=False,status='confirmed',contact_checks=dict(empty=False,opposed_recent=True,supported=False))
    def test_cancel(self):
        self.unknown=False
        self.assertEqual(deliver(self,dict(epoch=1,call=['c','move',dict(frame='world')]),2),'cancelled')
    def test_no_write(self):
        self.unknown=True
        with self.assertRaises(RuntimeError):deliver(self,dict(epoch=1,call=None),1)
    def test_no_release(self):
        self.unknown=False
        self.assertEqual(deliver(self,dict(epoch=1,call=['c','gripper',dict(command='open')]),1),'unsupported')

if __name__=='__main__':
    if not __debug__:raise RuntimeError('assertions required')
    for tag in ['ES06','ES07']:
        result=check(tag)
        print(tag,result['extension'])
    for tag in ['ES09','ES10','ES11','ES12','ES13','ES14','ES15','ES16']:
        print(tag,score(tag)['verified'])
    assert measure('FS06')['registered'] is None
    assert measure('FS07')['registered'] is False
    unittest.main()
