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
