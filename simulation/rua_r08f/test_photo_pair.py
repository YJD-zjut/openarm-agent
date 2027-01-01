import base64
from copy import deepcopy
from hashlib import sha256
from io import BytesIO
import json
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch
from PIL import Image

from .photo_pair import CAM,PREFIX,TITLE,Frames,PinObservation
from ._fast_rua.conversation import Conversation


def shot(n,goal='task',k='K',transform='T'):
    img=Image.new('RGB',(384,384),(n,n,0))
    p=BytesIO()
    img.save(p,format='PNG')
    pic=PREFIX+base64.b64encode(p.getvalue()).decode()
    body=dict(steps=n,status='confirmed',locked=False,time=n/2,id='s'+str(n))
    sample=dict(hashes={CAM:sha256(img.tobytes()).hexdigest(),CAM+'_T':transform,CAM+'_K':k},
                state=body,snapshot_id='i'+str(n))
    frame=dict(snapshot=dict(snapshot_id=sample['snapshot_id'],state_id=body['id']),body=body)
    parts=[dict(type='text',text=json.dumps(frame)),dict(type='text',text=CAM),
           dict(type='image_url',image_url=dict(url=pic))]
    w=dict(messages=[dict(role='system',content='same'),dict(role='user',content=TITLE+
            json.dumps(dict(event_id=goal))),dict(role='user',content=parts)],tools=['unmodified'])
    return sample,w


class Base:
    readonly=diagnostic=unknown=False
    active_task_event='task'
    def __init__(self):
        self.events=[]
        self.log=SimpleNamespace(inflight=False)
    def delivery(self,w,out):pass
    def event(self,kind,**kw):
        self.events.append((kind,kw))
        return 'task' if kind=='current_user_task' else str(len(self.events))
    def prepare_context(self,raw,spent):return raw


class Mock(PinObservation,Base):pass


class TestPhotos(TestCase):
    def setUp(self):
        self.h=Frames()
        self.start,self.a=shot(10)
        self.end,self.b=shot(34)
        self.h.record('sample','obs',self.start)
        self.h.record('current_user_task','task',{})
        self.h.accepted(self.a)
        self.h.record('sample','later',self.end)

    def test_identity_no_reencoding_no_changes(self):
        old=deepcopy(self.b)
        for mode,first in [('pinned',self.a),('repeat',self.b)]:
            w,meta=self.h.pair(self.b,mode)
            self.assertEqual(old,self.b)
            self.assertEqual(w['messages'][:-1],old['messages'])
            self.assertEqual(w['tools'],old['tools'])
            c=w['messages'][-1]['content']
            self.assertEqual([c[2],c[4]],[r['messages'][2]['content'][2] for r in (first,self.b)])
            self.assertEqual(meta['image_bytes'],sum(len(c[i]['image_url']['url']) for i in (2,4)))
            self.assertNotIn('_picture',json.dumps(c))

    def test_not_cross_goal_or_camera(self):
        prior=deepcopy(self.h)
        for s,w in [shot(34,goal='other'),shot(34,k='new'),shot(34,transform='elsewhere'),shot(10),shot(9)]:
            self.h.record('sample','new',s)
            self.assertIsNone(self.h.pair(w)[1])
        prior.record('research_followup','new',{})
        self.assertIsNone(prior.anchor)
        self.assertIsNone(prior.frame)

    def test_no_misattribution(self):
        for bad in ('wrong_image','wrong_state','unknown','duplicate','bad_label'):
            a,b=deepcopy(self.end),deepcopy(self.b)
            if bad=='wrong_image':a['hashes'][CAM]='changed'
            if bad=='wrong_state':a['state']['id']='stale'
            if bad=='unknown':a['state']['status']='unknown'
            if bad=='duplicate':b['messages'].append(b['messages'][-1])
            if bad=='bad_label':b['messages'][-1]['content'][1]['text']='wrist'
            self.h.record('sample','later',a)
            self.assertIsNone(self.h.pair(b)[1])

    def test_unconfirmed_or_full_does_not_displace(self):
        s=Mock()
        s.event('sample',**self.start)
        s.event('current_user_task')
        s.delivery(self.a,{'error':'bad'})
        self.assertIsNone(s._frames.anchor)
        s.delivery(self.a,{'choices':[{}]})
        s.event('sample',**self.end)
        for prop in ('readonly','unknown','diagnostic'):
            with patch.object(s,prop,True):
                self.assertIs(s.prepare_context(self.b,0),self.b)
        with patch.object(s.log,'inflight',True):
            self.assertIs(s.prepare_context(self.b,0),self.b)
        with patch('r01_v2_count.count',return_value=30000):
            self.assertIs(s.prepare_context(self.b,0),self.b)
        with patch('r01_v2_count.count',return_value=20000):
            w=s.prepare_context(self.b,0)
            self.assertEqual(len(w['messages']),4)
            self.assertEqual(w['max_tokens'],12760)

    def test_fast_rua_pinned_history(self):
        c=Conversation('',images_max=2,images_low=2)
        items=[c.picture(self.h.anchor.raw,str(i),pinned=i==0) for i in range(3)]
        c.user('history',items)
        self.assertEqual(c.trim(),[2])
        self.assertEqual([r['number']for r in c.for_record()[-1]['content']
                          if r['type']=='picture'],[1,3])
