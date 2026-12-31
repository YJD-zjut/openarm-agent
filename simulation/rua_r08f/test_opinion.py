from types import SimpleNamespace
from concurrent.futures import Future
from unittest import TestCase
from unittest.mock import patch
from .opinion import MotionOpinion


class Fake:
    def __init__(self):
        self.log=SimpleNamespace(inflight=False)
        self.arm=SimpleNamespace(run=SimpleNamespace(name='run'))
        self.active_task_event='task'
        self.readonly=self.unknown=self.diagnostic=False
        self.events=[]
        self.review_jobs={'ref':Future()}

    def current(self):return {'locked':False}
    def event(self,k,**data):self.events.append((k,data))
    def delivery(self,w,r):pass
    def prepare_context(self,w,spent):return w


class Session(MotionOpinion,Fake):pass


class TestDraft(TestCase):
    def setUp(self):
        self.s=Session()
        self.src=dict(run='run',body='Panda',step=10,capture_ns=11,evidence='hash')
        self.s.event('auto_opinion',task='task',call_id='c',source=self.src,
                     reference='ref',returned_ns=18,offered=True)
        self.reply=dict(task='task',call_id='c',step=10,capture_ns=11,evidence='hash',
                        ready_ns=20,status='advice',text='test')
        self.w={'messages':[]}

    def test_pending_late_once(self):
        self.assertIs(self.s.prepare_context(self.w,0),self.w)
        self.s.review_jobs['ref'].set_result(self.reply)
        with patch('r01_v2_count.count',return_value=1000):
            w=self.s.prepare_context(self.w,0)
        self.assertIn('test',w['messages'][-1]['content'])
        self.assertTrue(self.s.events[-1][1]['late'])
        self.s.delivery(w,{'choices':[{}]})
        self.assertTrue(self.s.events[-1][1]['included'])
        self.assertIs(self.s.prepare_context(self.w,0),self.w)

    def test_wrong_task(self):
        self.s.review_jobs['ref'].set_result(self.reply)
        self.s.active_task_event='other'
        self.assertIs(self.s.prepare_context(self.w,0),self.w)

    def test_isolated(self):
        self.s.review_jobs['ref'].set_result(self.reply)
        self.s.unknown=True
        self.assertIs(self.s.prepare_context(self.w,0),self.w)

    def test_changed_source(self):
        self.s.review_jobs['ref'].set_result(dict(self.reply,evidence='wrong'))
        self.assertIs(self.s.prepare_context(self.w,0),self.w)

    def test_capacity(self):
        self.s.review_jobs['ref'].set_result(self.reply)
        with patch('r01_v2_count.count',return_value=32000):
            self.assertIs(self.s.prepare_context(self.w,0),self.w)
