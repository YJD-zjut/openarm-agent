import copy
import json
import unittest
from pathlib import Path
from r02_exchange import project

class Exchange(unittest.TestCase):
    def setUp(self):
        fixture = json.loads(Path(__file__).with_name('r02_b9.json').read_text())
        self.rows = fixture['events']
        self.ref = fixture['reference']
        self.x = self.ref['execution']

    def test_real(self):
        self.assertEqual(project(self.rows,self.x),self.ref)
        self.assertIsNone(self.ref['learning_eligibility'])

    def test_feedback_not_seen(self):
        self.assertIsNone(project(self.rows[:-1],self.x)['feedback_wire'])

    def test_reject(self):
        for kind,key,value in [('receipt','call_id','wrong'),('experience','decision','wrong'),
                                ('execution','observation','stale'),('dispatch','cmd',{}),
                                ('effect','id','other/28'),('experience','receipt_hash','')]:
            with self.subTest(kind=kind,key=key):
                rows=copy.deepcopy(self.rows)
                next(r for r in reversed(rows) if r['kind']==kind)[key]=value
                with self.assertRaises(ValueError):
                    project(rows,self.x)
        with self.assertRaises(ValueError):
            project(self.rows+self.rows[-1:],self.x)

if __name__=='__main__':
    unittest.main()
