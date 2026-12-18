"""No actuation. Replay D06 exact programs with recorded component receipts."""
import json,time,unittest
from pathlib import Path
from r03c import program

def replay(alias):
    p,=Path('r03c_data/D06').glob('?'*32+'.jsonl')
    rows=list(map(json.loads,p.read_bytes().splitlines()))
    receipts={x['call_id']:x['result'] for x in rows if x['kind']=='receipt'}
    saved={}
    for x in rows:
        if x['kind']!='decision' or x['intent']['name']!='workspace':continue
        calls=[c for c in rows if c['kind']=='component' and c['parent']==x['id']]
        def dispatch(name,args):
            c=calls.pop(0)
            if (name,args)!=(c['tool'],c['args']) or name not in ('hand_geometry','surface_point','preview_move'):
                raise ValueError('different or unsupported replay')
            return receipts[c['child']]
        a=x['intent']['args']
        r=program(a['code'],saved,dispatch,time.monotonic()+5,output_alias=alias)
        if calls or 'result' not in r:raise ValueError(str(r)[:90])
        saved[a['key']]=r['result']
    return saved

class Output(unittest.TestCase):
    def test_d06(self):
        old,new=replay(False),replay(True)
        self.assertEqual(len(old),8)
        self.assertTrue(all(v is None for v in old.values()))
        self.assertTrue(all(isinstance(v,dict) and v for v in new.values()))
        self.assertEqual(new['read_probe'],new['probe_bottle'])
        self.assertEqual(new['plan_check']['preview'],new['approach_view'])
        self.assertEqual(new['approach_view']['preview']['ref'],'p1')
    def test_priority(self):
        for code,v in [('out=1',1),('out=2;result=None',None),('result=3;out=4',3),('x=0',None)]:
            r=program(code,{},None,time.monotonic()+5,output_alias=True)
            self.assertEqual(r['result'],v)
