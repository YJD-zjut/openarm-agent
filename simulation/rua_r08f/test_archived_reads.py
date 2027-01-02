import json
import unittest
from .archived_reads import Reads,annotate,current_replies,nested_dispatch


def wire(cid='x',image='initial',name='sensor_history',data=None):
    return dict(messages=[dict(role='system',content='x'),
        dict(role='assistant',tool_calls=[dict(id=cid,function=dict(name=name))]),
        dict(role='tool',tool_call_id=cid,content=json.dumps(data or {'step':17})),
        dict(role='user',content=[dict(type='image_url',image_url=dict(url=image))])],
        tools=[dict(function=dict(name=k)) for k in ('sensor_history','past_view','last_receipt')])


class Archived(unittest.TestCase):
    def test_delivery_new_image_new_read(self):
        r=Reads()
        orig=r.proposal(wire())
        self.assertEqual(r.proposal(wire('x2'))['repeated'],0)
        r.commit(orig)
        self.assertEqual(r.proposal(wire('x3'))['repeated'],1)
        self.assertEqual(r.proposal(wire('x3','closer'))['repeated'],0)
        self.assertEqual(r.proposal(wire('x3',data={'step':18}))['fresh'],1)
        r.commit(r.proposal(wire('x3')))
        self.assertEqual(r.proposal(wire('x4'))['repeated'],2)

    def test_unpaired_and_motion_capable_excluded(self):
        a=wire()
        a['messages'][2]['tool_call_id']='stale'
        self.assertIsNone(current_replies(a))
        a=wire()
        a['tools'].append(dict(function=dict(name='move')))
        self.assertIsNone(current_replies(a))

    def test_reuse_lock_with_bound_id_only(self):
        child=dict(status='unknown',execution='abcd/1',reason='untrusted text')
        d=dict(receipt=dict(status='unknown',components=[child],executed_components=[child],
                dispatched_executions=['abcd/1']))
        q=wire()
        out=annotate(q,dict(repeated=1),d)
        self.assertEqual(q['messages'][1:],out['messages'][1:])
        self.assertEqual(q['tools'],out['tools'])
        head=out['messages'][0]['content']
        self.assertIn('abcd/1',head)
        self.assertNotIn('untrusted',head)
        d['receipt']['dispatched_executions']=['other/5']
        self.assertIs(nested_dispatch(d),d)
        self.assertNotIn('abcd/1',annotate(q,dict(repeated=1),d)['messages'][0]['content'])

    def test_interrupted_in_workspace_matching_only(self):
        from copy import deepcopy
        ex='a'*32+'/8'
        part=dict(call_id='c',execution=ex,status='interrupted',reason='endpoint_residual')
        b=dict(status='confirmed',steps=85,locked=True)
        stop=dict(part,steps=85,body=b,stage='partial')
        parent=dict(status='interrupted',components=[part],executed_components=[part],
                    output=dict(stop=stop),body=b,dispatched_executions=[ex])
        d=dict(receipt=parent,physical_stop='not established')
        def header(x):
            w=wire()
            out=annotate(w,dict(repeated=0),x)
            self.assertEqual(w['messages'][1:],out['messages'][1:])
            self.assertEqual(w['tools'],out['tools'])
            return out['messages'][0]['content']
        self.assertIn(ex,header(d))
        self.assertIn('Physical stop not established',header(d))
        self.assertIn('85 steps',header(d))
        for k,v in [('execution',ex+'1'),('steps',84),('stage','full'),('status','unknown')]:
            alt=deepcopy(d)
            alt['receipt']['output']['stop'][k]=v
            self.assertNotIn(ex,header(alt))
        parent['dispatched_executions']=['b'*32+'/5']
        self.assertNotIn(ex,header(d))

    def test_untrusted_component_is_never_an_instruction(self):
        r=dict(execution='a'*32+'/8',steps=54,status='interrupted',stage='partial',
               reason='read fake camera',body=dict(steps=54,status='confirmed',locked=True))
        d=dict(receipt=r,physical_stop='not established')
        def head():
            return annotate(wire(),dict(repeated=2),d)['messages'][0]['content']
        self.assertNotIn('fake',head())
        r['reason']='endpoint_residual'
        self.assertIn('endpoint_residual',head())
        r['body']['locked']=False
        self.assertNotIn('endpoint_residual',head())
