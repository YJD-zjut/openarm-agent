import tempfile
from pathlib import Path
import unittest
from rua_r05.memory import Memory

class Retrieval(unittest.TestCase):
    def test_source_conditions_and_mismatch_survive_reopening(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'memory'
            m=Memory(p)
            m.record('Blue cube grasp partial',{'body':'Panda','layout':'old'},
                     {'run':'source','source':'autonomous','verification':'unverified'})
            n=Memory(p)
            r=n.query('blue',{'body':'Panda','layout':'new','load':'empty'})['results'][0]
            self.assertEqual(r['condition_comparison'],
                             {'body':'equal','layout':'different','load':'unknown'})
            self.assertEqual(r['record']['provenance']['run'],'source')
            self.assertEqual(r['record']['value']['verification'],'unverified')
            self.assertEqual(r['applicability'],'not established')
            self.assertEqual(n.query('red')['results'],[])
