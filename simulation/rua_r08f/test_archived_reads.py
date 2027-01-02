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
