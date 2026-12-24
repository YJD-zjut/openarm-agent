import unittest
from types import SimpleNamespace
from rua_r05.test_pure_read_batches import choice,WithImages
from rua_r05.duplex import DuplexSession
from rua_r06.read_pair import PlanReads


class Full(PlanReads,DuplexSession):pass


class Pair(unittest.TestCase):
    def setUp(self):
        self.s=object.__new__(Full)
        self.s.diagnostic=self.s.unknown=self.s.readonly=False
        self.s.log=SimpleNamespace(inflight=False)
        self.snap={'snapshot_id':'s'}
        self.a=('route_options',{'ref':'p6'})
        self.b=('plan_image',{'ref':'p6','camera':'agentview'})

    def test_order(self):
        for p in ((self.a,self.b),(self.b,self.a),(self.a,self.a),(('hand_geometry',{}),self.a,self.b)):
            r=self.s.parse_calls(choice(*p),self.snap,spatial=True)
            self.assertEqual([(n,a) for _,n,a in r],list(p))

    def test_exclusions(self):
        for name in ('observe','move','gripper','execute_plan','preview_move','follow_plan'):
            r=self.s.parse_calls(choice(self.a,self.b,(name,{})),self.snap,spatial=True)
            self.assertTrue(all(n=='invalid_batch' for _,n,_ in r))
        for obj,k in [(self.s,v) for v in ('unknown','readonly','diagnostic')]+[(self.s.log,'inflight')]:
            setattr(obj,k,True)
            r=self.s.parse_calls(choice(self.a,self.b),self.snap,spatial=True)
            self.assertTrue(all(n=='invalid_batch' for _,n,_ in r))
            setattr(obj,k,False)
        r=self.s.parse_calls(choice(self.a,self.b),None,spatial=True)
        self.assertTrue(all(n=='invalid_batch' for _,n,_ in r))
        c=choice(self.a,self.b)
        c['message']['tool_calls'][1]['id']='0'
        with self.assertRaises(ValueError):self.s.parse_calls(c,self.snap,spatial=True)


def compare(root):
    import json
    old=object.__new__(WithImages)
    old.diagnostic=False
    t=Pair()
    t.setUp()
    for turn in (30,32,35,38):
        c=json.loads((root/f'{turn}.response').read_bytes())['choices'][0]
        prior=old.parse_calls(c,t.snap,spatial=True)
        new=t.s.parse_calls(c,t.snap,spatial=True)
        assert all(n=='invalid_batch' for _,n,_ in prior)
        assert new==[(v['id'],v['function']['name'],json.loads(v['function']['arguments'])) for v in c['message']['tool_calls']]
        print(turn,prior,new)

if __name__=='__main__':
    from pathlib import Path
    import sys
    compare(Path(sys.argv[1]))
