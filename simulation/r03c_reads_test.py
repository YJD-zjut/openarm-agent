import json,pathlib,time,unittest
from unittest.mock import patch

from r03c_reads import Reporter,ReadBatch
from r03c import program

class BatchTest(unittest.TestCase):
    def test_reads(self):
        p=pathlib.Path('r03c_data/C25')
        c=json.loads((p/'9.response').read_bytes())['choices'][0]
        s=ReadBatch.__new__(ReadBatch)
        a,b=s.parse_calls(c,None,spatial=True)
        self.assertEqual([a[1],b[1]],['recall','workspace'])
        def substitute(self,cid,k,x):
            if k=='workspace':
                return program(x['code'],{},lambda name,kw:self.actor('nested',name,kw),time.monotonic()+5)
            self.assert_read(k)
            return dict(status='read',world_m=[0,0,0],quality='mock')
        s.assert_read=lambda k:self.assertEqual(k,'surface_point')
        with patch.object(Reporter,'actor',substitute):
            r=s.actor(*b)
            self.assertEqual(len(r['result']),10)
            for k in ['move','execute_plan','gripper','observe','follow_plan']:
                args=dict(b[2],code=f"result=call('{k}')")
                self.assertEqual(s.actor(b[0],b[1],args)['stop']['status'],'not_started')
                self.assertFalse(s.read_program)
        c['message']['tool_calls'][0]['function']['name']='move'
        self.assertTrue(all(t[1]=='invalid_batch' for t in s.parse_calls(c,None,spatial=True)))
    def test_attributes(self):
        for code in ["result=saved.items()","result=saved.get.__globals__","result=saved.get('a').__class__","result=call.__call__('move')"]:
            self.assertIn('error',program(code,{},None,time.monotonic()+5))
