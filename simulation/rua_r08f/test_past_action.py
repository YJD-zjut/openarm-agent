"""Provenance, scope, freshness and non-executability of past public annotations."""
import json
from copy import deepcopy
from unittest import TestCase

from .past_action import PreviousAction,TITLE,boundary


class TestPastAction(TestCase):
    def setUp(self):
        self.cursor=PreviousAction()
        u='b'*32
        self.goal=u+'/3'
        self.cursor.event('current_user_task',self.goal,{})
        self.cmd=dict(name='move',arguments='{"x":1}')
        self.call=dict(function=self.cmd,id='aaa',type='function')
        self.r=dict(execution=u+'/10',status='motion_completed',body=dict(
            status='confirmed',locked=False,time=3.5,steps=70,eef=[0,0,1],gap_m=.05,contact_checks={}),
            physical_feedback=dict(request=dict(name='move',args=dict(x=1)),
                                   accepted={},stop='motion_completed',end_s=3.5,end_step=70))
        self.cursor.event('receipt',u+'/11',dict(result=self.r,call_id='aaa'))
        start=[dict(role='system',content='world'),dict(role='user',
                    content=TITLE+json.dumps(dict(event_id=self.goal,task='Weigh the bottle')))]
        self.seen=dict(messages=start+[dict(role='assistant',content='It feels heavy.',reasoning='private',
                        tool_calls=[self.call]),dict(role='tool',tool_call_id='aaa',content=json.dumps(self.r))])
        self.refs=[dict(index=4,calls=[self.cmd]),dict(index=5,status='motion_completed',
                   execution=u+'/10',historical_boundary_only=boundary(self.r))]
        self.header='Historical references (not active instructions). Use recall(index) for a prior text record. '
        self.wire=dict(messages=start+[dict(role='user',content=self.header+json.dumps(self.refs)),
                                  dict(role='assistant',tool_calls=[dict(id='qq')])])

    def test_restores_only_known_public_text(self):
        before=deepcopy(self.wire)
        self.cursor.accepted(self.seen)
        for mode in ('receipt','comment'):
            out,meta=self.cursor.render(self.wire,mode)
            self.assertEqual(meta['indices'],[4,5])
            self.assertEqual(before,self.wire)
            self.assertEqual(out['messages'][:-1],before['messages'])
            note=out['messages'][-1]
            self.assertEqual(set(note),{'role','content'})
            self.assertEqual('It feels heavy.' in note['content'],mode=='comment')
            self.assertNotIn('private',note['content'])

    def test_changed_feedback_call_or_identity_is_not_evidence(self):
        for m in [dict(tool_call_id='different'),dict(content=json.dumps(dict(self.r,body=dict(
                  self.r['body'],eef=[2,3,4])))),dict(content=json.dumps(dict(self.r,status='unknown')))]:
            alt=deepcopy(self.seen)
            alt['messages'][-1].update(m)
            self.cursor.accepted(alt)
            self.assertIsNone(self.cursor.note)
        self.seen['messages'][-2]['tool_calls'][0]['function']['name']='not_move'
        self.cursor.accepted(self.seen)
        self.assertIsNone(self.cursor.note)

    def test_no_cross_goal_unbound_repetition_or_stale_quote(self):
        self.cursor.accepted(self.seen)
        self.assertIsNotNone(self.cursor.note)
        for suffix in ['\nActive goal received at original message index 4. Earlier records predate it.',
                       '\nActive goal received but no cutoff']:
            wire=deepcopy(self.wire)
            wire['messages'][2]['content']+=suffix
            self.assertEqual(self.cursor.render(wire),(wire,None))
        for extra in [self.seen['messages'][-1],self.seen['messages'][-2]]:
            wire=deepcopy(self.wire)
            wire['messages'].append(extra)
            self.assertEqual(self.cursor.render(wire),(wire,None))
        self.cursor.event('research_followup','b'*32+'/14',{})
        self.assertEqual(self.cursor.render(self.wire),(self.wire,None))

    def test_duplicate_or_wrong_reference_and_new_action(self):
        self.cursor.accepted(self.seen)
        for refs in [self.refs*2,[self.refs[0],dict(self.refs[1],index=6)],
                     [self.refs[0],dict(self.refs[1],historical_boundary_only={})]]:
            wire=deepcopy(self.wire)
            wire['messages'][2]['content']=self.header+json.dumps(refs)
            self.assertEqual(self.cursor.render(wire),(wire,None))
        self.cursor.event('receipt','b'*32+'/32',dict(result=dict(self.r,status='unknown'),call_id='new'))
        self.assertEqual(self.cursor.render(self.wire),(self.wire,None))

    def test_mixin_uses_live_events_only_after_receipt_and_acceptance(self):
        from .past_action import ShowPastAction
        from types import SimpleNamespace

        class Parent:
            def event(self,k,**v):
                return v.get('eid',self.active_task_event)
            def delivery(self,*args):pass
            def prepare_context(self,payload,spent):return payload

        class Example(ShowPastAction,Parent):
            unknown=diagnostic=readonly=False
            log=SimpleNamespace(inflight=False)
        actor=Example()
        actor.active_task_event=self.goal
        actor.event('current_user_task')
        actor.event('receipt',result=self.r,call_id='aaa')
        actor.delivery(self.seen,{'error':'failed'})
        self.assertIsNone(actor._past.note)
        actor.delivery(self.seen,{'choices':[{}]})
        self.assertIsNotNone(actor._past.note)
        for key in ('unknown','diagnostic','readonly'):
            setattr(actor,key,True)
            self.assertIs(actor.prepare_context(self.wire,0),self.wire)
            setattr(actor,key,False)
        actor.event('dispatch',execution='pending')
        self.assertIs(actor.prepare_context(self.wire,0),self.wire)
        self.assertIsNone(actor._past.note)
        actor.event('receipt',result={'status':'motion_completed','execution':None},call_id='bad')
        self.assertIsNone(actor._past.note)
