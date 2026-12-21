import unittest,json
from unittest.mock import patch
from r04b_window import room,define
from r04b_session import Session
from r01_v2_count import usage
from r01_v2_agent import send_http
from r04a_scope import scoped
from r03f_evidence import root,events
from r04b_trace import review

class Contracts(unittest.TestCase):
    def test_room(self):
        self.assertEqual(room(32759),1)
        for invalid in (0,True,32760,32768):self.assertRaises(ValueError,room,invalid)
        r=dict(usage=dict(prompt_tokens=15124,completion_tokens=4601,total_tokens=19725))
        self.assertEqual(usage(15124,r,output_limit=room(15124)),19725)
        self.assertRaises(ValueError,usage,15124,r)
        self.assertRaises(ValueError,usage,15123,r,output_limit=room(15123))
        self.assertRaises(ValueError,usage,15124,r,output_limit=4600)

    def test_timeout_scope(self):
        with patch('r01_v2_agent.http.client.HTTPConnection') as c:
            for cap,left,want in [(None,float('inf'),None),(None,7,7),(75,float('inf'),75)]:
                send_http(b'',left,timeout=cap)
                self.assertEqual(c.call_args.kwargs['timeout'],want)

    def test_history_and_capacity(self):
        from r03g2_test import fake
        from r01_a11 import PROMPT
        s=fake()
        s.__class__=Session
        s.records=[]
        payload=dict(messages=[dict(role='system',content=PROMPT),dict(role='user',content='test')],tools=s.model_tools,max_tokens=4096)
        with patch('r03g2.count',return_value=16000),patch('r04b_session.count',return_value=16000):
            out=s.prepare_context(payload,0)
        self.assertEqual(out['max_tokens'],16760)
        self.assertIn('tracked body',out['messages'][0]['content'])
        self.assertEqual(payload['messages'][0]['content'],PROMPT)
        self.assertRaises(ValueError,define,out)

    def test_mixed(self):
        log=events('R04S151')
        receipts={e['call_id']:e['result'] for e in log if e['kind']=='receipt'}
        for i in [6,23,24,53]:
            c=json.loads((root/'R04S151'/f'{i}.response').read_bytes())['choices'][0]
            batch=Session.__new__(Session).parse_calls(c,None,spatial=True)
            for cid,k,a in batch:
                self.assertEqual(k,'invalid_batch')
                self.assertFalse(scoped(receipts[cid])['batch_feedback']['dispatched'])

    def test_table_release(self):
        ends=list(review('R04S145')['boundaries'].values())
        self.assertTrue(any(e['contact_checks']['opposed_recent'] and e['contact_checks']['supported'] for e in ends))
        self.assertTrue(next(e for e in ends if e['action']=='release')['contact_checks']['empty'])
