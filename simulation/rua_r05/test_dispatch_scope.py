import unittest,json
from unittest.mock import Mock,patch
from rua_r05.dispatch_scope import project,expand


class Scope(unittest.TestCase):
    def setUp(self):
        self.w=dict(messages=[dict(role='system',content='s'),
            dict(role='assistant',tool_calls=[dict(id='q',function=dict(name='last_receipt'))]),
            dict(role='tool',tool_call_id='q',content=json.dumps(dict(
                status='not_started',reason='unavailable or invalid reference')))],
            tools=[dict(function=dict(name=n))for n in ('last_receipt','past_view')])
        self.d=dict(receipt=dict(execution='id',status='unknown',secret='hidden'))

    def test_unknown_and_no_mutation(self):
        old=json.dumps(self.w)
        v=project(self.w,self.d)
        self.assertEqual(v['messages'][-2:],self.w['messages'][-2:])
        self.assertIn('unknown',str(v))
        self.assertNotIn('hidden',str(v))
        self.assertEqual(json.dumps(self.w),old)
        self.assertNotIn('historical_dispatch',str(project(self.w,self.d,keep=False)))

    def test_no_unbound_or_unrestricted(self):
        self.assertIs(project(self.w,None),self.w)
        self.w['messages'][-1]['tool_call_id']='other'
        self.assertIs(project(self.w,self.d),self.w)
        self.w['messages'][-1]['tool_call_id']='q'
        self.w['tools'].append(dict(function=dict(name='move')))
        self.assertIs(project(self.w,self.d),self.w)

    def test_no_change_success(self):
        self.w['messages'][-1]['content']='{"status":"read"}'
        self.assertIs(project(self.w,self.d),self.w)

    @patch('r01_v2_count.count',return_value=32768)
    def test_capacity_fallback(self,count):
        self.assertIs(expand(Mock(diagnostic=self.d),self.w),self.w)
        count.assert_called_once()
