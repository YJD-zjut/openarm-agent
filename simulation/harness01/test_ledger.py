from ledger import Episode
import tempfile,unittest,json
from pathlib import Path

class Tests(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.a,self.b=[Episode(t.name,body='test',policy='none',capability='mock') for _ in range(2)]
        for e in (self.a,self.b):
            self.addCleanup(e.file.close)
            e.observe('same',{'rgb':'hash'},1)
    def test_mix(self):
        a,b=self.a,self.b
        d=a.decide(a.obs,'replay','check')
        self.assertRaises(ValueError,b.begin,d,0)
        a.observe('later',{'rgb':'hash2'},2)
        self.assertRaises(ValueError,a.begin,d,0)
    def test_partial(self):
        a=self.a
        d=a.decide(a.obs,'self','move')
        self.assertRaises(ValueError,a.begin,d,1)
        x=a.begin(d,0)
        self.assertRaises(ValueError,a.begin,d,0)
        self.assertRaises(ValueError,a.finish,'other',{})
        a.finish(x,dict(operation_number=1,status='interrupted'))
        self.assertIsNone(a.obs)
        o=a.observe('new',{'rgb':'new'},3)
        self.assertRaises(ValueError,a.begin,a.decide(o,'self','move'),1)
    def test_advice(self):
        a=self.a
        self.assertRaises(ValueError,a.decide,a.obs,'assisted','check')
        d=a.decide(a.obs,'assisted','check',support=['external/2'])
        x=a.begin(d,0)
        a.finish(x,dict(status='read'))
        self.assertRaises(ValueError,a.begin,d,0)
        self.assertRaises(ValueError,a.finish,x,{})
        rows=list(map(json.loads,Path(a.file.name).read_text().splitlines()))
        self.assertEqual(rows[-1]['decision'],d)
        self.assertEqual(rows[-1]['observation'],a.obs)
        self.assertIsNone(rows[-3]['adopted'])
    def test_unknown(self):
        a=self.a
        x=a.begin(a.decide(a.obs,'deterministic','probe'),0)
        a.finish(x,dict(status='unknown'))
        self.assertTrue(a.locked)
if __name__=='__main__':unittest.main()
