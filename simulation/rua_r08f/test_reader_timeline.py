from unittest import TestCase
from .reader_timeline import chain, evidence
import json


class TestLink(TestCase):
    def setUp(self):
        self.op=dict(during={'source':'v','hashes':['1','2']},turn=1,attempt='op',cid='c',
                     status='completed',tool='move',next_actor=3,side=dict(turn=2,before_last_step=True))
        self.interval=dict(attempt='op',cid='c',turn=1,first_ns=1,last_ns=10,returned_ns=12)
        self.frame=dict(public=dict(evidence_id='v',phase='lift',attempt_id='op'),call_id='c',
                        sampled_ns=3,published_ns=4)
        self.reply=dict(turn=2,rid='r',cid='c',submit_ns=5,reply_ns=9,join_ns=13,before_last_step=True)
        self.actor=dict(turn=3,role='actor',submit_ns=14,reply_ns=20)
        self.query=dict(turn=2,role='proposal',request_id='r',image_sha=['1','2'],submit_ns=6,reply_ns=8,
                          sha256='h',usage=dict(completion_tokens=8))
        self.draft=dict(text='sample',draft_turn=2,source='v',ready_before_last_step=True)

    def link(self):
        req=dict(messages=[dict(role='tool',tool_call_id='c',
                                content=json.dumps(dict(uncommitted=self.draft)))])
        return chain(self.op,self.interval,self.frame,self.reply,self.actor,self.query,'sample',req)['read']

    def test_receipt_is_not_consumption(self):
        self.assertTrue(self.link()['complete_before_last'])
        self.assertEqual(self.link()['delivery'],'exact')
        self.draft['source']='other'
        self.assertEqual(self.link()['delivery'],'not matched')

    def test_invalid_link_and_clock(self):
        for record,key,value in [(self.query,'image_sha',['2','1']),(self.frame,'sampled_ns',0),
                                 (self.actor,'submit_ns',12),(self.reply,'reply_ns',11)]:
            old=record[key]
            with self.subTest(key=key),self.assertRaises(ValueError):
                record[key]=value
                self.link()
            record[key]=old

    def test_local_controls(self):
        self.assertFalse(evidence('062')['delivery'])
        for tag,n in (('079',1),('080',2),('081',2),('082',1)):
            self.assertEqual(evidence(tag)['delivery'],{'exact':n})


class TestProvisional(TestCase):
    def test_candidate_cannot_cross_into_commit_or_change_id(self):
        from .reader_timeline import raw_proposals,ensure_retired
        draft=dict(tool_calls=[dict(id='v',function=dict(name='read',arguments='{}'))])
        msg=dict(tool_calls=[dict(id='w',function=dict(name='new',arguments='{}'))])
        calls=raw_proposals(draft)
        close=dict(proposals=calls,decision=raw_proposals(msg),reason='new_decision',host_ns=7)
        row=dict(event='runtime_call',stage='withdrawn',cid='v',host_ns=6)
        def run(rows,m=msg):
            ensure_retired(rows,close,calls,dict(reply_ns=3),m)
        run([row])
        for rows in ([],[row,row],[dict(row,host_ns=2)],[dict(row,host_ns=8)],
                     [dict(row,stage='committed')],[row,dict(row,stage='committed')]):
            with self.subTest(rows=rows),self.assertRaises(ValueError):
                run(rows)
        with self.assertRaises(ValueError):
            run([row],draft)

    def test_tool_only_intent_compared_verbatim(self):
        sample=TestLink()
        sample.setUp()
        proposed=[dict(call_id='a',tool='r',raw_arguments='{}')]
        def sent(actual):
            raw=dict(sample.draft,text=None,calls=actual)
            req=dict(messages=[dict(role='tool',tool_call_id='c',
                                    content=json.dumps(dict(uncommitted=raw)))])
            return chain(sample.op,sample.interval,sample.frame,sample.reply,
                         sample.actor,sample.query,None,req,proposals=proposed)['read']['delivery']
        self.assertEqual(sent(proposed),'exact')
        self.assertEqual(sent([]),'not matched')
        self.assertEqual(sent([dict(proposed[0],raw_arguments='{"x":1}')]),'not matched')
