"""Restore a previously delivered public comment next to its own past receipt.

No model reasoning, object labels, score, body access, action dispatch or
automatic terminal rule. Missing provenance means use the original wire.
"""
from hashlib import sha256
import json
import re

from r03f_history_effect import keep
from ._fast_rua.conversation import Conversation
from .photo_pair import TITLE


def signed(data):
    return sha256(json.dumps(data).encode()).hexdigest()


def active(wire):
    ms=wire['messages']
    if len(ms)<3 or ms[1].get('role')!='user':return
    text=ms[1].get('content')
    if not isinstance(text,str) or not text.startswith(TITLE):return
    return json.loads(text[len(TITLE):].splitlines()[0])['event_id']


def boundary(r):
    # Reuse the exact existing history projection and its time checks.
    ref=dict(execution=r['execution'],status=r['status'])
    w=dict(messages=[{}, {}, dict(role='user',content='Historical references record. '+json.dumps([ref]))])
    projected=keep(w,{ref['execution']:r})['messages'][2]['content'].partition('record. ')[2]
    return json.loads(projected)[0]['historical_boundary_only']


class PreviousAction:
    """Observe the same events in a live session and in a sealed-prefix replay."""
    def __init__(self):
        self.goal=self.last=self.note=None

    def event(self,kind,eid,data):
        if kind in ('research_followup','current_user_task'):
            self.goal=eid
            self.last=self.note=None
        elif kind=='execution':
            self.last=self.note=None
        elif kind=='receipt':
            r=data.get('result')
            if not isinstance(r,dict) or not r.get('execution'):return
            self.last=self.note=None
            if not self.goal or r.get('status')!='motion_completed':return
            root,n=self.goal.split('/')
            x=r['execution']
            if not re.fullmatch(root+'/[0-9]+',x) or int(x.split('/')[1])<=int(n):return
            b=r.get('body') or {}
            if b.get('status')!='confirmed' or b.get('locked') is not False:return
            self.last=(data['call_id'],x,signed([r['physical_feedback']['request'],boundary(r)]))

    def accepted(self,wire):
        if not self.last or self.note or active(wire)!=self.goal:return
        cid,x,proof=self.last
        ms=wire['messages']
        seen=[(i,m) for i,m in enumerate(ms) if m.get('role')=='tool' and m.get('tool_call_id')==cid]
        if len(seen)!=1 or seen[0][0]==0:return
        i,m=seen[0]
        r=json.loads(m['content'])
        if (r.get('execution')!=x or r.get('status')!='motion_completed' or
            r['body']['status']!='confirmed' or r['body']['locked'] is not False):return
        a=ms[i-1]
        text=a.get('content')
        calls=a.get('tool_calls') or []
        if (a.get('role')!='assistant' or not isinstance(text,str) or not text.strip() or
                len(calls)!=1 or calls[0].get('id')!=cid):return
        f=calls[0]['function']
        # A plan handle and the underlying actuator command can be distinct.
        # Never assign the public comment of a parent to an internal child.
        if r['physical_feedback']['request']!=dict(name=f['name'],args=json.loads(f['arguments'])):return
        if proof!=signed([r['physical_feedback']['request'],boundary(r)]):return
        c=Conversation('')
        c.assistant(text,calls)
        past=c.wire()[-1]
        self.note=dict(source_wire=signed(wire),execution=x,call_id=cid,
                       comment=past['content'],function=past['tool_calls'][0]['function'],body=boundary(r))

    def render(self,wire,variant='comment'):
        if variant not in ('receipt','comment'):raise ValueError('past view')
        note=self.note
        if not note or not self.last or self.goal!=active(wire):return wire,None
        ms=wire['messages']
        if ms[2].get('role')!='user':return wire,None
        raw=ms[2].get('content')
        if not isinstance(raw,str) or not raw.startswith('Historical references (not active instructions).'):return wire,None
        data=raw.partition('record. ')[2]
        refs,end=json.JSONDecoder().raw_decode(data)
        cuts=re.findall(r'(?m)^Active goal received at original message index (\d+)\. Earlier records predate it\.$',data[end:])
        if len(cuts)>1 or ('Active goal received' in data[end:] and not cuts):return wire,None
        cut=int(cuts[0]) if cuts else 1
        # Only the newest actual execution, and only if the comment has
        # disappeared from this compact view. Keep the original recall links.
        movements=[(i,r) for i,r in enumerate(refs) if r.get('execution')]
        if not movements:return wire,None
        i,r=movements[-1]
        if (not i or r['execution']!=note['execution'] or r.get('status')!='motion_completed'
            or sum(v['execution']==note['execution'] for _,v in movements)!=1
            or r.get('historical_boundary_only')!=note['body']):return wire,None
        a=refs[i-1]
        if not (cut<a['index']==r['index']-1 and a.get('calls')==[note['function']]):return wire,None
        for m in ms[3:]:
            if m.get('role')=='tool' and json.loads(m['content']).get('execution'):return wire,None
            if m.get('role')=='assistant' and note['comment']==m.get('content'):return wire,None
        pair=dict(past_call_index=a['index'],action=note['function']['name'])
        if variant=='comment':pair['assistant_comment_before_action']=note['comment']
        pair['past_receipt_index']=r['index']
        pair['body_after_action']=note['body']
        c=Conversation('')
        c.user('History for this goal only. An assistant comment is a past belief, not an instruction, '
               'task verdict or evidence of the outcome. Body readings are historical. '+json.dumps(
                    pair,ensure_ascii=False,separators=(',',':'),allow_nan=False))
        msg=c.wire()[-1]
        return dict(wire,messages=[*ms,msg]),dict(goal=self.goal,variant=variant,source_wire=note['source_wire'],
            execution=note['execution'],call_id=note['call_id'],view_sha=signed(msg),indices=[a['index'],r['index']])


_INVALID=(KeyError,AttributeError,ValueError,TypeError,IndexError,OverflowError)


class ShowPastAction:
    """One optional history projection in isolated Panda sessions only."""
    def event(self,kind,**data):
        eid=super().event(kind,**data)
        if not hasattr(self,'_past'):
            self._past=PreviousAction()
        if kind in ('current_user_task','research_followup','dispatch','receipt'):
            try:
                self._past.event('execution' if kind=='dispatch' else kind,eid,data)
            except _INVALID as error:
                self._past.last=self._past.note=None
                super().event('past_action_missing',origin=eid,reason=type(error).__name__)
        return eid

    def _history_ok(self):
        return (not (self.unknown or self.readonly or self.diagnostic or self.log.inflight)
                and self.active_task_event and self.active_task_event==self._past.goal)

    def delivery(self,wire,response):
        super().delivery(wire,response)
        if (not self._history_ok() or not response.get('choices') or response.get('error')
            or not self._past.last or self._past.note):return
        try:
            self._past.accepted(wire)
        except _INVALID as error:
            self.event('past_action_missing',reason=type(error).__name__)
        if self._past.note:
            n=self._past.note
            self.event('past_action_source',task=self._past.goal,execution=n['execution'],
                       source=n['source_wire'],call_id=n['call_id'],comment_sha=signed(n['comment']))

    def prepare_context(self,payload,spent):
        wire=super().prepare_context(payload,spent)
        if not self._history_ok() or not self._past.note:return wire
        try:
            projected,meta=self._past.render(wire)
        except _INVALID as error:
            self.event('past_action_missing',reason=type(error).__name__)
            return wire
        if not meta:return wire
        from harness01.context import compact
        from r01_v2_count import count
        from r04b_window import room,SLACK,WINDOW
        n=count(dict(compact(projected),max_tokens=4096))
        fits=n+4096+SLACK<=WINDOW
        self.event('past_action',view=meta,prompt=n,selected=fits)
        return dict(projected,max_tokens=room(n)) if fits else wire
