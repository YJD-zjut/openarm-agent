import time,unittest
from r03c import program

class Generators(unittest.TestCase):
    def test_aggregate_actual_read_protocol(self):
        seen=[]
        def read(name,args):
            self.assertEqual(name,'surface_point')
            seen.append(args['x'])
            return dict(status='read',world_m=[0,0,args['x']*.01])
        code='result=max(call("surface_point",x=x)["world_m"][2] for x in range(3))'
        out=program(code,{},read,time.monotonic()+10)
        self.assertEqual(seen,[0,1,2])
        self.assertEqual(out,dict(result=.02))

    def test_reject_before_any_subcall(self):
        for tail in ('import os','result=(x.__class__ for x in [1])',
                     'result=sum(open(x) for x in ["a"])','result=(getattr(x,"a") for x in [1])'):
            seen=[]
            with self.subTest(tail=tail):
                out=program('call("move",x=1)\n'+tail,{},lambda *a:seen.append(a),time.monotonic()+10)
                self.assertEqual(seen,[])
                self.assertIn('error',out)

    def test_lazy_values_and_json_output(self):
        out=program('g=(1/x for x in [0]);result=7',{},lambda *a:None,time.monotonic()+10)
        self.assertEqual(out,dict(result=7))
        out=program('result=(x for x in [1])',{},lambda *a:None,time.monotonic()+10)
        self.assertIn('error',out)
