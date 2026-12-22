import json,tempfile,unittest
from pathlib import Path
from rua_r05.memory_delivery import audit

class Delivery(unittest.TestCase):
    def test_conditions_are_checked_and_adoption_unknown(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)
            call=dict(id='c',type='function',function=dict(name='query_memory',
                      arguments='{"conditions":{"scene":"new","load":"held"}}'))
            found=dict(record=dict(key='e',revision=1,provenance=dict(run='old'),
                       value=dict(conditions=dict(scene='old'))),
                       condition_comparison=dict(scene='different',load='unknown'),
                       applicability='not established')
            def write(name,x):p.joinpath(name).write_text(json.dumps(x))
            write('1.wire',dict(tools=[dict(function=dict(name='query_memory'))]))
            write('1.response',dict(choices=[dict(message=dict(tool_calls=[call]))]))
            feedback=dict(role='tool',tool_call_id='c',content=json.dumps(
                dict(status='read',memory=dict(results=[found]))))
            nxt=dict(messages=[dict(role='assistant',tool_calls=[call]),feedback])
            write('2.wire',nxt)
            r=audit(p,1)['cases'][0]
            self.assertTrue(r['delivered'])
            self.assertIsNone(r['adoption'])
            self.assertIsNone(r['behavioral_benefit'])
            found['condition_comparison']['scene']='equal'
            feedback['content']=json.dumps(dict(status='read',memory=dict(results=[found])))
            write('2.wire',nxt)
            with self.assertRaises(ValueError):audit(p,1)
            nxt['messages']=[feedback];write('2.wire',nxt)
            with self.assertRaises(ValueError):audit(p,1)
