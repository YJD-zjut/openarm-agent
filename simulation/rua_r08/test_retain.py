from types import SimpleNamespace as NS
from unittest.mock import patch
from unittest import TestCase
from hashlib import sha256
from rua_r08.retain import RetainGrid

class Base:
    def event(self,*a,**kw):pass
    def delivery(self,w,r):pass
    def prepare_context(self,p,spent):return p

class Toy(RetainGrid,Base):
    active_task_event='g'
    readonly=unknown=False
    log=NS(inflight=False)
    arm=NS(run=NS(name='r'))

class Test(TestCase):
    def setUp(self):
        self.m=dict(role='user',content=[dict(type='text',text='Historical agentview thumbnails, No current snapshot or motion authority.'),
            dict(type='image_url',image_url=dict(url='data:image/png;base64,YQ=='))])
        self.s=s=Toy()
        s.extra=self.m
        s.event('gallery_prepared',call_id='c',consumer='g',run='r',grid=dict(image_sha256=sha256(b'a').hexdigest()))
        self.w=dict(messages=[dict(role='system'),dict(role='user',content='task'),dict(role='assistant'),dict(role='tool')])
    def send(self):self.s.delivery(dict(messages=[self.m]),dict(choices=[1]))
    def skip(self):self.assertIs(self.w,self.s.prepare_context(self.w,0))
    def test_unseen(self):
        self.s.delivery(self.w,dict(choices=[1]))
        self.skip()
    def test_boundary(self):
        self.send()
        self.s.event('research_followup')
        self.skip()
    def test_block(self):
        self.send()
        for k,v in [('unknown',True),('readonly',True),('active_task_event','other'),('log',NS(inflight=True))]:
            with patch.object(self.s,k,v):self.skip()
    def test_project(self):
        self.send()
        with patch('rua_r08.retain.budget',return_value=(1000,5000)):
            w=self.s.prepare_context(self.w,0)
            self.assertEqual(w['messages'][1],self.m)
            self.assertEqual(w['messages'][2:],self.w['messages'][1:])
            self.assertIs(w,self.s.prepare_context(w,0))
        with patch('rua_r08.retain.budget',return_value=(30000,None)):self.skip()
