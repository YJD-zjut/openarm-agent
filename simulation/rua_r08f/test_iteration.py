from copy import deepcopy
import json
from time import monotonic
from unittest import TestCase
from .cell import Cell
from .inspection import order


class TestIteration(TestCase):
    def execute(self,code,*,enabled=True):
        args=dict(code=code)
        c=Cell('t',{},monotonic()+10,lambda *a,**k:None,output_alias=True,echo_value=True,
               data_inspection=enabled)
        self.addCleanup(c.cancel)
        for b in json.dumps(args):
            c.feed(b)
        def no_rpc(*a):raise AssertionError('unexpected call')
        v=c.finish('t',args,no_rpc)
        self.assertIsNone(c.changes)
        return v

    def test_iterable(self):
        code="a=[]\nfor j,x in enumerate([{'a':3},{'b':4}],1):\n    a.append([j,list(x.keys())])\nresult=a"
        self.assertEqual(self.execute(code),{'result':[[1,['a']],[2,['b']]]})
        self.assertIn('error',self.execute(code,enabled=False))
        self.assertEqual(self.execute('result=[i for i,x in enumerate([3,2])]'),dict(result=[0,1]))
        self.assertEqual(self.execute('r=4'),dict(result=None))
        self.assertIn('error',self.execute('result=r'))

    def test_no_dynamic_access(self):
        for bad in ('call.__class__','x=enumerate.__dict__','enumerate=3','import os',
                    'f=call\nf("x")','result=list(_keys({}))','str([call])'):
            with self.subTest(code=bad):
                self.assertIn('error',self.execute(bad))

    def test_adjacent_better_only(self):
        a=dict(preview_id='a',yaw_deg=0,extra_inspection_move=False,projected_border_px=-7.)
        b=dict(a,preview_id='b',yaw_deg=90,projected_border_px=0.)
        c=dict(a,preview_id='c',inspection_for='a',projected_border_px=17.,extra_inspection_move=True)
        result=dict(options=[b,a,c],executed=False)
        old=deepcopy(result)
        self.assertEqual(order(result),dict(result,options=[b,c,a]))
        self.assertEqual(result,old)
        for change in ({'projected_border_px':-2.},{'combined_border_px':-2.},
                       {'yaw_deg':50},{'inspection_for':'x'},{'nominal_transport':'other'}):
            r=dict(options=[b,a,dict(c,**change)])
            self.assertIs(order(r),r)
