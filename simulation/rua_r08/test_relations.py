import unittest
from types import SimpleNamespace as NS
from unittest.mock import patch
from rua_r07b.test_spatial import hand
from rua_r08.relations import compare,PlanRelations,matching,endpoint

def read():
    return dict(status='read',state_id='s',measured_sim_s=1,
                query=dict(snapshot_id='k',camera='cam',x=10,y=12),
                visible_region=dict(inner_world_min_max_m=[[.02,-.01,.01],[.05,.03,.04]]))

class Echo:
    def event(self,*a,**k):return 1
    def feedback(self,cid,result):return result
    def current(self):return dict(id='s',time=1)
    def check_binding(self,*a):return self.fresh

class View(PlanRelations,Echo):
    unknown=readonly=diagnostic=False
    log=NS(inflight=False)
    snapshot=dict(snapshot_id='k')
    plans={'p':dict(snapshot='k',prediction=dict(end={}))}
    paths={'p':[]}
    arm=NS(run=__import__('pathlib').Path('.'),data={})
    fresh=True

class T(unittest.TestCase):
    def test_signed(self):
        self.assertEqual(compare(hand(),[('x',read())])['rows'][0][-3:],[-10,0,30])
        q=read()
        q['visible_region']['inner_world_min_max_m']=None
        self.assertIsNone(compare(hand(),[('x',q)]))
    def test_stale(self):
        q=read()
        for s,k in [(dict(id='s',time=1),'y'),(dict(id='b',time=1),'k'),(dict(id='s',time=2),'k')]:
            self.assertFalse(matching(q,s,k))
        with self.assertRaises(ValueError):endpoint(None,None,[],dict(end=None))
    @patch('rua_r08.relations.endpoint',return_value=hand())
    def test_scope(self,calc):
        v=View()
        v.event('sample')
        v.event('receipt',call_id='c',result=read())
        r=dict(status='read',ref='p',**v.plans['p'])
        self.assertIn('visible_pad_intervals',v.feedback('a',r))
        self.assertNotIn('visible_pad_intervals',r)
        for key in ('unknown','readonly','diagnostic'):
            setattr(v,key,True)
            self.assertIs(v.feedback('a',r),r)
            setattr(v,key,False)
        v.fresh=False
        self.assertIs(v.feedback('a',r),r)
        v.fresh=True
        v.event('sample')
        self.assertIs(v.feedback('a',r),r)
        calc.assert_called_once()

from rua_r08.option import Option
class Contract(unittest.TestCase):
    def test_document_only(self):
        import copy
        class Prior:
            model_tools=[dict(function=dict(name=n,parameters=dict(properties=dict(
                continuation=dict(type='string',enum=['contact_checked']))))) for n in ('move','preview_move','read')]
        class V(Option,Prior):pass
        before=copy.deepcopy(Prior.model_tools)
        result=V().model_tools
        for r in result[:2]:
            self.assertIn('supported=false',r['function']['parameters']['properties']['continuation'].pop('description'))
        self.assertEqual(result,before)
        self.assertEqual(Prior.model_tools,before)

class TestSpan(unittest.TestCase):
    def test_projection_is_not_a_decision(self):
        from rua_r08.relations import signed_span
        import numpy as np
        a=np.array([[0,0,0],[4,4,4]])
        b=np.array([[1,4,5],[2,6,6]])
        np.testing.assert_equal(signed_span(a,b),[1,0,-1])
        np.testing.assert_equal(signed_span(b,a),signed_span(a,b))
        self.assertNotIn('axis_overlap_mm',compare(hand(),[('x',read())]))
        self.assertIsNone(compare(hand(),[],spans=True))
        self.assertEqual(compare(hand(),[('x',read())],spans=True)['axis_overlap_mm']['rows'][0][0],'x')
