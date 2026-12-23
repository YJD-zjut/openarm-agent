import json
import unittest
from r03g2_context import directory
from rua_r05.archive_prompt import DUAL, SAVED, DETAIL, REFS, READ, project


class Archive(unittest.TestCase):
    def setUp(self):
        self.history = [dict(role='user')] * 4 + [dict(role='assistant')]
        self.w = dict(tools=[dict(function=dict(name=k)) for k in ('past_view','last_receipt')],
                      messages=[dict(role='system',content='base'+DUAL+'[2]'+SAVED+
                                     json.dumps(['key'+DETAIL])+DETAIL+'{"3":"id"} suffix'),
                                dict(role='user',content=READ),
                                dict(role='user',content=REFS+READ+'[{"index":3}]'),
                                dict(role='tool',content=READ)])

    def test_indices_without_recall(self):
        for history, expected in [(self.history, '2 through 3'),
                                  (self.history[:2]+self.history[-1:], None)]:
            note=directory(self.w,history)['messages'][2]['content']
            self.assertNotIn('recall',note)
            if expected:
                self.assertIn(expected,note)
            else:
                self.assertNotIn('through',note)

    def test_archive(self):
        before=json.dumps(self.w)
        out=project(self.w)
        self.assertEqual(json.dumps(self.w),before)
        self.assertIs(project(out),out)
        self.assertIs(out['tools'],self.w['tools'])
        self.assertTrue(out['messages'][0]['content'].endswith('past_view(index): [2] suffix'))
        for candidate in (out,directory(out,self.history)):
            m=candidate['messages']
            self.assertNotIn('recall',m[0]['content']+m[2]['content'])
            self.assertEqual(m[1]['content'],READ)
            self.assertIs(m[3],self.w['messages'][3])
            self.assertIn('3',m[2]['content'])

    def test_regular(self):
        self.w['tools'].append(dict(function=dict(name='recall')))
        self.assertIs(project(self.w),self.w)
        self.assertIn('via recall',directory(self.w,self.history)['messages'][2]['content'])

    def test_optional_historical_reads_do_not_advertise_missing_recall(self):
        for name in ('read_asset','query_memory','sensor_history','read_review'):
            self.w['tools'].append(dict(function=dict(name=name)))
        result=project(self.w)
        self.assertNotIn('recall',result['messages'][0]['content']+result['messages'][2]['content'])
        self.assertIs(result['tools'],self.w['tools'])
        self.w['tools'].append(dict(function=dict(name='observe')))
        self.assertIs(project(self.w),self.w)

    def test_without_projection(self):
        self.w['messages'][2]=dict(role='user',content=[dict(type='image_url')])
        self.assertIs(project(self.w)['messages'][2],self.w['messages'][2])

    def test_full_pipeline(self):
        from unittest.mock import patch
        from r03g2_test import fake
        from r01_a11 import PROMPT
        from rua_r05.workspace import Session
        s=fake()
        s.__class__=Session
        s.records=[]
        s.diagnostic={'receipt':{}}
        s.saved={'asset':1}
        image=dict(role='user',content=[dict(type='text',text='{"snapshot":{}}')]+[dict(type='image_url',image_url={'url':'img'})]*2)
        messages=[dict(role='system',content=PROMPT),dict(role='user',content='test'),image,
                  dict(role='assistant',content='x'),dict(role='assistant',content='y')]
        payload=dict(messages=messages,tools=s.model_tools,max_tokens=4096)
        with patch('r03g2.count',side_effect=[39000,35000,9000]),patch('r04b_session.count',return_value=9000):
            out=s.prepare_context(payload,0)
        self.assertIn('Historical directory only',out['messages'][2]['content'])
        self.assertNotIn('recall',str(out))
        self.assertNotIn('saved keys',str(out))
        self.assertEqual(out['tools'],payload['tools'])
