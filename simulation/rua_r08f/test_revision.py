from copy import deepcopy
from types import SimpleNamespace
import unittest
from .revision import revision,confirmed,proposal,inputs,Owner


class RevisionChecks(unittest.TestCase):
    def test_not_a_tool_receipt(self):
        raw=dict(role='user',content=[dict(type='text',text='snapshot')])
        fields=dict(time=1,steps=1,quat=[1,0,0,0],eef=[.1,.2,.3],gap_m=.02,
                    id='private123',contact_checks=dict(never_expose=True))
        m=inputs(fields,raw,{'a':2})
        before=deepcopy(m)
        picture=dict(role='user',content=[dict(type='text',text='h123 Not a current snapshot or permission. new')])
        after=revision(m,('privateCID','observe',{}),picture)
        self.assertEqual(before,m)
        self.assertTrue(after[-1]['content'][0]['text'].endswith('new'))
        for x in ('private123','never_expose','privateCID','h123','tool_call_id'):
            self.assertNotIn(x,str(after))
        self.assertEqual({x['role'] for x in after},{'user','system'})

    def test_malformed_or_duplicate(self):
        c=dict(id='test',type='function',function=dict(name='observe',arguments='{}'))
        def tool(cs):return dict(finish_reason='tool_calls',message=dict(role='assistant',tool_calls=cs))
        self.assertEqual(proposal(tool([c])),('test','observe',{}))
        for calls in ([c,c],[c,dict(c,id='b')],[dict(c,function=dict(name='gripper',arguments='{}'))],
                      [dict(c,function=dict(name='move',arguments='{"frame":"snapshot_tcp"}'))]):
            with self.assertRaises(ValueError):proposal(tool(calls))
        owner=Owner('r',lambda *a,**kw:None)
        self.assertTrue(owner.withdraw('test'))
        with self.assertRaises(RuntimeError):
            owner.invoke(*proposal(tool([c])),None,origin='native',snapshot='r')

    def test_closed_handoff(self):
        status=dict(status='confirmed',locked=False,contact_checks=dict(empty=False,supported=False,opposed_recent=True))
        s=SimpleNamespace(unknown=False,log=SimpleNamespace(inflight=False),current=lambda:status,arm=SimpleNamespace(run=SimpleNamespace(name='r')))
        ok=dict(status='motion_completed')
        self.assertTrue(confirmed(s,ok,'r'))
        self.assertFalse(confirmed(s,ok,'other'))
        self.assertFalse(confirmed(s,dict(status='partial'),'r'))
        for attr in ('locked','unknown','inflight','empty'):
            status['locked']=attr=='locked'
            s.log.inflight=attr=='inflight'
            s.unknown=attr=='unknown'
            status['contact_checks']['empty']=attr=='empty'
            self.assertFalse(confirmed(s,ok,'r'))
