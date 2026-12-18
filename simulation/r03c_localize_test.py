import unittest,json,numpy as np
from pathlib import Path
from r03c_localize import Localized
from r03_plan import locations

class Overlap(unittest.TestCase):
    def test_gap(self):
        a=locations([dict(finger=f,palm=0) for f in [1,2,0,3]],[[0],[1],[2],[3]],5,lambda q:(q,None))
        self.assertEqual([(r['first'],r['last']) for r in a['finger']],[(0,1),(3,3)])
        self.assertFalse(a['palm'])
        self.assertEqual(a['goal_index'],5)
    def test_archive(self):
        p=Path('r03c_data')
        root=Path(json.loads((p/'inventory.json').read_bytes())['C18']['root'])
        records=[r for r in json.loads((p/'C18.json').read_bytes())['plans'] if r['kind']=='workspace_plan']
        self.assertEqual(len(records),2)
        with np.load(root/'0.npz') as frame:
            for i,r in enumerate(records):
                old=r['record']['prediction']
                new=Localized.predict_path(root/'actual.xml',frame,frame['arm_q'],old['target'])
                a=new.pop('overlap_location')
                print(i,a)
                for key in old.keys()-{'seconds'}:self.assertEqual(old[key],new[key])
                if i==1:
                    self.assertTrue(a['finger'])
                    self.assertLess(a['finger'][-1]['last'],a['goal_index'])
