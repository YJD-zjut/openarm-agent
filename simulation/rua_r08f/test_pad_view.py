import json
from copy import deepcopy
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch
import numpy as np
from .pad_view import Samples,MeasuredPads,add


class Parent:
    def prepare_context(self,wire,spent):return wire
    def event(self,key,**data):self.events.append((key,data))
    def current(self):return self.state


class Session(MeasuredPads,Parent):pass


class TestPads(TestCase):
    def setUp(self):
        self.c=Samples()
        self.c.record('sample','frame',dict(snapshot_id='img',state=dict(id='start',time=1)))
        self.c.record('current_user_task','goal',{})
        self.q=dict(query=dict(camera='camera',x=1,y=2,snapshot_id='img'),state_id='start',
            status='read',measured_sim_s=1,visible_region=dict(inner_world_min_max_m=[[0,0,0],[.05,.05,.05]]))
        self.state=dict(id='after',steps=10,time=2,status='confirmed',locked=False,gap_m=.05,
                        eef=[.013,0,.1],quat=[0,0,0,1])
        self.r=dict(execution='actual',status='motion_completed',measured_time=2,body=deepcopy(self.state),
            physical_feedback=dict(request=dict(name='move'),accepted=dict(state_id='start'),start_s=1,end_s=2,end_step=10))
        self.aux=dict(time=2,site_world_m=[.013,0,.1],site_to_world=np.eye(3).tolist(),
                      boxes=[dict(link=k+'_tip',center_site_m=[0,y,0],half_site_m=[.01,.01,.01])
                             for k,y in [('L',-.025),('R',.025)]])
        self.data=dict(time=2,steps=10,quat=np.array(self.state['quat']),eef=np.array(self.state['eef']),
                       hand=json.dumps(self.aux))
        self.wire=dict(messages=[])
        for k,r in [('query',self.q),('movement',self.r)]:
            self.c.record('receipt',k,dict(result=r,call_id=k))
            self.wire['messages'].append(dict(role='tool',tool_call_id=k,content=json.dumps(r)))

    def view(self):return self.c.evidence(self.wire,'goal',self.state,self.data)

    def test_signs_and_only_presented(self):
        v=self.view()
        self.assertEqual(v['rows'],[['query','camera',1,2,20.,35.,-40.]])
        expanded=add(self.wire,v)
        self.assertEqual(expanded['messages'][:-1],self.wire['messages'])
        self.wire['messages'].pop(0)
        self.assertIsNone(self.view())

    def test_pose_and_timestamp(self):
        for k,value in [('steps',9),('time',1),('eef',np.zeros(3)),('hand',json.dumps(dict(self.aux,time=1)))]:
            self.assertIsNone(self.c.evidence(self.wire,'goal',self.state,dict(self.data,**{k:value})))

    def test_wrong_receipt_and_duplicate(self):
        for msg in self.wire['messages']:
            with self.subTest(msg=msg['tool_call_id']):
                with patch.dict(msg,content='{}'):self.assertIsNone(self.view())
        self.wire['messages'].append(self.wire['messages'][0])
        self.assertIsNone(self.view())

    def test_new_goal_or_unknown(self):
        for d in (dict(status='unknown'),dict(locked=True),dict(id='other')):
            with patch.dict(self.state,d):self.assertIsNone(self.view())
        self.c.record('research_followup','other',{})
        self.assertIsNone(self.view())

    def test_receipt_chain(self):
        for d in [dict(request=dict(name='gripper')),dict(start_s=1),dict(accepted=dict(state_id='old'))]:
            cur=deepcopy(self.c)
            fb=dict(self.r['physical_feedback'],start_s=2,end_s=3,accepted=dict(state_id='after'))
            fb.update(d)
            cur.record('receipt','second',dict(call_id='second',result=dict(self.r,measured_time=3,
                body=dict(self.state,time=3),physical_feedback=fb)))
            self.assertFalse(cur.last)
            self.assertFalse(cur.regions)

    def test_supplement_never_displaces_history(self):
        s=Session()
        s._pad_samples=self.c
        s.unknown=s.readonly=s.diagnostic=False
        s.active_task_event='goal'
        s.log=SimpleNamespace(inflight=False)
        s.arm=SimpleNamespace(data=self.data)
        s.state=self.state
        s.events=[]
        with patch('r01_v2_count.count',return_value=31500):
            self.assertIs(s.prepare_context(self.wire,0),self.wire)
        with patch('r01_v2_count.count',return_value=17000):
            out=s.prepare_context(self.wire,0)
            self.assertEqual(out['messages'][:-1],self.wire['messages'])
            self.assertEqual(out['max_tokens'],15760)
            s.log.inflight=True
            self.assertIs(s.prepare_context(self.wire,0),self.wire)
