from r03f_history_audit import *
from r03f_retention import build
import unittest,copy
class Test(unittest.TestCase):
    def test_no_new_observations(self):
        for tag in ['FS41','FS42']:
            a=json.loads(build(tag,False))
            b=json.loads(build(tag,True))
            for row in history(b):
                if 'historical_boundary_only' in row:
                    self.assertIn('execution',row)
            b['messages'][2]=a['messages'][2]
            self.assertEqual(a,b)
    def test_chain(self):
        a=audit('FS41')
        self.assertTrue(all(r['added'][-1][-1]=='pose_without_support' for r in a[20:]))
        self.assertNotIn('pose_without_support',str(a[:20]))
    def test_mismatch(self):
        a=json.loads(build('FS41',False))
        r=next(e['result'] for e in events('FS41') if e['kind']=='receipt' and e['result'].get('physical_feedback'))
        def apply(v):return keep(a,{r['execution']:v})
        x=copy.deepcopy(r)
        x['body']['steps']+=1
        with self.assertRaises(ValueError):apply(x)
        with self.assertRaises(ValueError):apply(dict(r,status='partial'))
        x['physical_feedback']['stop']='unknown'
        row=next(i for i in history(apply(x)) if i.get('execution')==r['execution'])
        self.assertEqual(set(row['historical_boundary_only']),{'action','stop'})
