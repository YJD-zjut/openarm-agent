from r03f_alignment import pair,json,gzip,root
from r03f_jaw_timing import timing
import unittest,copy
class Alignment(unittest.TestCase):
    def test_records(self):
        for x in map(json.loads,(root/'FS48.jsonl').read_bytes().splitlines()):
            self.assertEqual(timing(x['tag']),x)
    def test_bad_pair(self):
        d=root/'FS47'
        def read(path):return list(map(json.loads,gzip.open(d/path)))
        a=[x for x in read('a11.jsonl.gz') if not x['terminal']][-9]
        b=read('evaluation/loads.jsonl.gz')[-9]
        self.assertTrue(pair(a,b))
        for field in ['address','gap_m']:
            q=copy.deepcopy(b)
            q['contacts'][0][field]+=1
            with self.assertRaises(AssertionError):pair(a,q)
        with self.assertRaises(AssertionError):pair(a,dict(b,solve_s=b['post_s']))
