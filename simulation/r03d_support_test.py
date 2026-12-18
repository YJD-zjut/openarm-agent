import json,gzip,copy,unittest
from pathlib import Path
from r01_a11_guard import Track,precheck
from r03d_support import validate,tabletop

class Surface(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with gzip.open(Path('r03c_data/D15/a11.jsonl.gz')) as f:
            cls.row=next(x for x in map(json.loads,f) if x['error'])
        cls.row['objects']={int(k):v for k,v in cls.row['objects'].items()}
    def tracker(self):
        import numpy as np
        t=Track()
        t.air=True
        t.body=19
        t.anchor=t.prev=np.array(self.row['objects'][19]['rel'])
        return t
    def test_recontact(self):
        t=self.tracker()
        self.assertEqual(t.update(self.row,'carry',True),'support recontact')
        t.until_support=True
        self.assertIsNone(t.update(self.row,'carry',True))
        self.assertTrue(t.facts['supported'])
        precheck(t.facts,{'grip':-1})
        r=copy.deepcopy(self.row)
        r['objects'][19]['links']=[]
        self.assertTrue(t.update(r,'carry',True))
    def test_exclusions(self):
        for case in ['other','palm','wronggeom','side','missing','lost','slip']:
            r=copy.deepcopy(self.row)
            t=self.tracker()
            t.until_support=True
            pair=next(p for p in r['pairs'] if set(p[2:4])=={1,19})
            if case=='other':r['objects'][19]['links'].append(21)
            if case=='palm':r['fingers'].append([12,19,False])
            if case=='wronggeom':pair[0]=5
            if case=='side':pair[6]=[1,0,0]
            if case=='missing':pair[7]=-1
            if case=='lost':r['fingers']=[]
            if case=='slip':t.anchor=t.anchor+.01
            self.assertTrue(t.update(r,'carry',True),case)
    def test_permission(self):
        facts=dict(empty=False,opposed_recent=True,supported=False)
        with self.assertRaises(ValueError):precheck(facts,{'grip':-1})
        cmd=dict(xyz=[0,0,.1],quat=[1,0,0,0],until_support=True)
        for z,g,f in [(.2,-1,facts),(.2,1,dict(facts,empty=True)),(.08,1,facts)]:
            with self.assertRaises(ValueError):validate(cmd,dict(eef=[0,0,z]),f,g)
