import json
import unittest
from pathlib import Path


class ReleaseEdgeEvidence(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        p=Path(__file__).with_name('review_release_edges.json')
        cls.data=json.loads(p.read_text())

    def test_s012_loses_table_support_while_bilateral(self):
        rows=self.data['rua_r06/results/R06S012'][-1]
        self.assertEqual(rows['status'],'unknown')
        before,first,later=rows['first_fault_context']
        self.assertTrue(before['table'] and before['sides']==[0,1])
        self.assertFalse(first['table'])
        self.assertEqual(first['sides'],[0,1])
        self.assertIsNone(rows['later_table_sample_untrusted'])

    def test_s013_loses_bilateral_then_table_returns_untrusted(self):
        rows=self.data['rua_r06/results/R06S013'][-1]
        self.assertEqual(rows['status'],'unknown')
        before,first,later=rows['first_fault_context']
        self.assertFalse(before['table'] and before['sides']==[0,1])
        self.assertFalse(first['table'])
        self.assertEqual(first['sides'],[0])
        returned=rows['later_table_sample_untrusted']
        self.assertIsNotNone(returned)
        self.assertTrue(returned['table'] and returned['sides']==[])

    def test_evidence_does_not_upgrade_unknown(self):
        for key,rows in self.data.items():
            if key.endswith(('S012','S013')):
                self.assertIn('unknown',[x['status'] for x in rows])


if __name__=='__main__': unittest.main()
