import json
import unittest
from .session_probe import Stateful
from .test_stream import events
from .panda_cell import interface


class Display(unittest.TestCase):
    def setUp(self):
        self.s=Stateful([dict(function=dict(name=k)) for k in ('workspace','step')])
        self.s.output_alias=True
        self.s.data_inspection=True
        self.s.asset_sources=True
        self.s.live_statements=False
        self.count=0
        self.calls=[]
        def actor(cid,k,a):
            self.calls.append(cid)
            return dict(status='read',ref='p'+str(len(self.calls)),data=[1,2])
        self.s.actor=actor

    def execute(self,code,key='x'):
        self.count+=1
        name=str(self.count)
        args=json.dumps(dict(key=key,code=code))
        src=(s.replace(b'"completion"',('"cid'+name+'"').encode()) for s in events(args,cid=name))
        return self.s.submit(self.count,src)[0]

    def test_rhs_not_evaluated_twice(self):
        v=self.execute("saved['x']=call('step')")
        self.assertEqual(len(self.calls),1)
        self.assertIsNone(v['output']['result'])
        self.assertEqual(v['output']['display'],dict(space='saved',name='x',value=self.s.saved['x']))
        self.assertIn('result_equals_display',v['components'][0])
        r=self.execute("x=call('step')")
        self.assertEqual(len(self.calls),2)
        self.assertEqual(r['output']['display']['value']['ref'],'p2')
        self.assertIsNone(self.s.saved['x'])
        self.assertEqual(self.s.cell_variables['x']['ref'],'p2')

    def test_summary_separate_and_primitive_receipts_remain(self):
        code="""r=call('step')
saved['r']=r
saved['rid']=r['ref']
saved['text']=str(r)[:1800]
saved['keys']=list(r.keys()) if isinstance(r,dict) else []
saved['summary']={k:r[k] for k in r.keys() if k not in ('images','data')}"""
        v=self.execute(code)
        self.assertEqual(v['output']['display']['value'],dict(status='read',ref='p1'))
        self.assertEqual(self.s.saved['rid'],'p1')
        self.assertEqual(self.s.saved['keys'],['status','ref','data'])
        self.assertEqual(self.s.saved['text'],str(self.s.saved['r']))
        self.assertEqual(v['components'][0]['result'],self.s.saved['r'])
        self.assertEqual(self.execute("list(saved['r'].values())")['output']['result'],['read','p1',[1,2]])
        self.assertEqual(self.execute("{k:v for k,v in saved['r'].items()}")['output']['result'],self.s.saved['r'])

    def test_error_after_real_rpc_keeps_bound_receipt_and_discards_changes(self):
        v=self.execute("r=call('step')\nsaved['r']=r\n1/0")
        self.assertEqual(len(self.calls),1)
        self.assertEqual(v['components'][0]['result']['ref'],'p1')
        self.assertEqual(v['components'][0]['call_id'],self.calls[0])
        self.assertIn('error',v['output'])
        self.assertFalse(self.s.saved or self.s.cell_variables)
        self.assertNotIn('display',v['output'])

    def test_no_new_dynamic_code_or_attribute_access(self):
        for code in ('call.__class__','x=[].keys()', 'isinstance(1,call)', 'str([call])',
                     "getattr({},'keys')", "x=({}).get", "import sys", "list(_keys({}))"):
            with self.subTest(code=code):
                self.assertIn('error',self.execute(code)['output'])
        self.assertFalse(self.s.saved or self.s.cell_variables)

    def test_no_stale_or_fictitious_display(self):
        self.execute('z=[5]')
        for code in ('z=(1,2)','x=1\nresult=None','z=5\n1','result=42\nz=5','x=7\ny=x=7',
                     'z=5\nif False:\n    x=1', "d='z'\nsaved[d]=5"):
            with self.subTest(code=code):
                self.assertNotIn('display',self.execute(code)['output'])
        self.s.sandbox_limits=(2,96,5,512)
        v=self.execute("saved['huge']='x'*700")
        self.assertIn('state_error',v['output'])
        self.assertNotIn('display',v['output'])
        self.assertNotIn('huge',self.s.saved)

    def test_legacy_contract_opt_in(self):
        self.s.data_inspection=False
        v=self.execute("saved['z']=2")
        self.assertNotIn('display',v['output'])
        self.assertIn('error',self.execute('list({}.keys())')['output'])
        tools=[dict(function=dict(name='workspace',description=''))]
        w=dict(messages=[dict(role='system',content='base')],tools=tools)
        with self.assertRaises(ValueError):interface(w,data_inspection=True)
        q,_=interface(w,retain_cells=True,data_inspection=True)
        self.assertIn('displayed separately',q['tools'][0]['function']['description'])
