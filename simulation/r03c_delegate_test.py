import unittest,json
from pathlib import Path
from types import SimpleNamespace as NS
from r03c_delegate import Delegate,choose
class Test(unittest.TestCase):
    def test_route(self):
        old=json.loads(Path('r03c_data/routes.json').read_bytes())
        for k,rs in old.items():
            rows=[dict(via=r['via'],complete=bool(r['end']),peak=r['peak']) for r in rs[1:]]
            start=json.loads(Path('r03c_data',k+'.json').read_bytes())['commands'][0]['eef']
            v=choose(start,rs[0]['target']['xyz'],rows)
            self.assertEqual(v,[start[0],-.24,.13] if k=='C18' else None)
    def test_non_dispatch(self):
        s=NS(snapshot=None,current=lambda:dict(contact_checks=dict(empty=True)),check_binding=lambda *x:False,
             plans={'p':dict(args=dict(frame='world'),prediction=dict(target={},end=dict(palm=4)))},
             prepare_motion=lambda *x:(None,{},0))
        a=dict(ref='p',route='auto')
        for arg in (a,dict(a,segments=4),dict(a,ref='gone')):
            with self.assertRaises(ValueError):Delegate.follow(s,arg,None)
        s.check_binding=lambda *x:True
        with self.assertRaisesRegex(ValueError,'endpoint'):Delegate.follow(s,a,None)
        s.current=lambda:dict(contact_checks=dict(empty=False))
        with self.assertRaisesRegex(ValueError,'empty'):Delegate.follow(s,a,None)
