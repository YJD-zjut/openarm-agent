from types import SimpleNamespace as NS
from unittest import TestCase
from hashlib import sha256
from rua_r08.coverage import Coverage
class Base:
    def event(self,kind,**kw):
        if kind=='coverage_note':self.note=kw
    def delivery(self,*a):pass
class TestCoverage(TestCase):
    def setUp(self):
        self.s=type('Session',(Coverage,Base),{})()
        self.s.arm=NS(run=NS(name='r'))
        self.s.active_task_event='task'
        self.s.event('current_user_task')
    def submit(self,cid,step=15,evidence='a',camera='agentview',send=True,error=False):
        s=self.s
        s.extra=dict(role='user',content=[dict(type='text',text='Historical a thumbnails, No current snapshot or motion authority.'),dict(type='image_url',image_url=dict(url='data:image/png;base64,YQ=='))])
        s.event('gallery_prepared',run='r',consumer='task',camera=camera,grid={'image_sha256':sha256(b'a').hexdigest()},sources=[dict(key=step,evidence=evidence)],call_id=cid)
        self.assertEqual('Same recorded' in s.extra['content'][0]['text'],bool(s.note['previous']))
        s.delivery(dict(messages=[dict(tool_call_id=cid),s.extra] if send else []),dict(choices=[1],error=error))
        return s.note['previous']
    def test_receipt(self):
        self.assertIsNone(self.submit('1',send=False))
        self.assertIsNone(self.submit('2',error=True))
        self.assertIsNone(self.submit('3'))
        self.assertEqual(self.submit('4'),'3')
        self.s.event('research_followup')
        self.assertIsNone(self.submit('5'))
    def test_identical_pixels_other_source(self):
        self.submit('1')
        self.assertIsNone(self.submit('2',step=20))
        self.assertIsNone(self.submit('3',camera='robot0_eye_in_hand'))
        self.assertIsNone(self.submit('4',evidence='b'))
