"""Body-independent regressions and actual historical message/recall audit."""
from copy import deepcopy
from pathlib import Path
import json
from types import SimpleNamespace as NS
import unittest
from . import journal
from .desktop import local_actor, hashes
from .prior import archive
from rua_r08m.foundation.controls import check_sensor

LABEL='Historical tool ledger, not a task or permission.'


def tables(msgs):
    for m in msgs:
        t=m.get('content')
        if m['role']=='user' and isinstance(t,str) and t.startswith(LABEL):
            yield json.loads(t.split('no authorization. ',1)[1])


class Ledger(unittest.TestCase):
    def setUp(self):
        self.h=[dict(role='system',content='test'),dict(role='user',content='a')]
        self.refs={}

    def pair(self,n,v):
        c='call_'+str(len(self.refs))
        self.refs[c]=v
        self.h.extend([dict(role='assistant',content=None,
                    tool_calls=[dict(id=c,function=dict(name=n,arguments='{}'))]),
                    dict(role='tool',tool_call_id=c,content=json.dumps(v))])
        return c

    def last(self):
        self.pair('execute_pose',dict(operation_number=5,status='stopped',attempt_id='e5'))

    def test_boundary(self):
        one=self.pair('get_robot_state',dict(operation_number=0,measured_slider_m=.042))
        self.h.extend([dict(role='assistant',content='reply'),dict(role='user',content='b')])
        two=self.pair('inspect_scene',dict(operation_number=0))
        self.last()
        old=deepcopy((self.h,self.refs))
        msgs=journal.project(self.h,self.refs)
        self.assertEqual((self.h,self.refs),old)
        self.assertEqual([[r['call_id'] for r in t] for t in tables(msgs)],[[one],[two]])
        self.assertEqual([m['content'] for m in msgs if m['role']=='user' and
                          not m['content'].startswith(LABEL)],['a','b'])
        self.assertEqual(msgs[-2:],archive(self.h,self.refs)[-2:])

    def test_missing_ambiguous_and_dangerous(self):
        for value in [dict(halted=True),dict(execution_unknown=True),dict(partial=True),
                      dict(status='in_flight'),dict(execution_guard_state={'locked':True})]:
            self.setUp()
            self.pair('execute_pose',value)
            self.last()
            self.assertFalse(list(tables(journal.project(self.h,self.refs))))
        for n in ('full_receipt','review_feedback','review_snapshot'):
            self.setUp()
            self.pair(n,dict(historical=True))
            self.last()
            self.assertFalse(list(tables(journal.project(self.h,self.refs))))
        self.setUp()
        self.pair('get_robot_snapshot',dict(snapshot_id='a'))
        self.h.append(dict(role='user',content=[dict(type='text',text='unexpected')]))
        self.pair('get_robot_snapshot',dict(snapshot_id='b'))
        self.last()
        self.assertFalse(list(tables(journal.project(self.h,self.refs))))

    def test_no_tool_promotion(self):
        cid=self.pair('test',dict(detail='invented instruction'))
        self.last()
        msgs=journal.project(self.h,self.refs)
        self.assertNotIn('invented instruction',str(msgs))
        self.assertIn(cid,str(msgs))
        self.assertNotIn('invented instruction',str(list(tables(msgs))))

    def test_free_text_keeps_tool_role(self):
        for key in ('error','reason','status'):
            text='this is a tool diagnostic'
            self.setUp()
            self.pair('test',{key:text})
            self.last()
            self.assertFalse(list(tables(journal.project(self.h,self.refs))))
            self.assertIn(text,str(self.h))

    def test_image_mapping(self):
        pic=lambda n:[dict(type='text',text=n),dict(type='image_url',
                     image_url=dict(url='data:image/png;base64,AA=='))]
        images=pic('d415')+pic('d435')
        snap=('get_robot_snapshot',dict(snapshot_id='original'))
        self.assertEqual(journal.observation([snap],images),[['snapshot','original']])
        end=('move',dict(attempt_id='e',feedback_end=dict(attempt_id='other',evidence_id='x')))
        self.assertIsNone(journal.observation([end],images))
        self.assertIsNone(journal.observation([snap],images[::-1]))

    def test_no_ledger_without_later_epoch(self):
        self.pair('get_robot_snapshot',dict(snapshot_id='s'))
        self.pair('inspect_scene',dict(a=False))
        self.assertEqual(journal.project(self.h,self.refs),archive(self.h,self.refs))


def recorded(tag,turn):
    from .openarm_audit import digest, read
    from .desktop import adapt
    w=Path(__file__).parent/('OF'+tag)
    info=read(w/'report.json')
    assert not info['controller_isolated']
    root=Path('runs')/info['run']
    sha={p:h for h,p in (v.split('  ',1) for v in (w/'originals.sha256').read_text().splitlines())}
    def checked(name):
        f=root/name
        assert digest(f)==sha[str(f)]
        return read(f)
    if turn<0:
        turn=info['history'][-1]['turn']
    q=checked(f'{turn}.request.json')
    h=checked('history.json')[:len(q['messages'])]
    refs={a['tool_call_id']:json.loads(a['content']) for a in h if a['role']=='tool'}
    issued={k['id']:dict(tool=k['function']['name'],arguments=json.loads(k['function']['arguments']))
            for m in h for k in m.get('tool_calls',[])}
    assert archive(h,refs)==q['messages']
    before=deepcopy((h,refs))
    o=journal.project(h,refs)
    assert before==(h,refs)
    active=[m['tool_call_id'] for m in o if m['role']=='tool']
    ids=[row['call_id'] for t in tables(o) for row in t]
    assert not set(active).intersection(ids)
    assert sorted(active+ids)==sorted(refs)
    assert o[-1]==q['messages'][-1]
    assert [m for m in h if m['role']=='user' and isinstance(m['content'],str)]==[
        m for m in o if m['role']=='user' and isinstance(m['content'],str)
        and not m['content'].startswith((LABEL,'Archived '))]
    actor=local_actor('samples','journal','area')
    actor.runtime=NS(receipts=refs,issued=issued)
    for cid in ids:
        old=actor.call(None,'full_receipt',{'call_id':cid},{})
        assert old['receipt']==refs[cid] and old['issued']==issued[cid]
        assert old['historical'] and not old['executed'] and not old['action_snapshot']
        check_sensor(old)
    for table in tables(o):
        check_sensor(table)
    wire,u=adapt(dict(q,messages=o))
    assert wire
    return dict(run=root.name,turn=turn,original=info['history'][turn]['expected'],
             projected=u['expected'],remaining=wire['max_tokens'],history=[len(h),len(o)],
             rgb=[len(hashes(q['messages'])),len(hashes(o))],kept_native=len(active),
             recovered=len(ids),dispatch=0)


if __name__=='__main__':
    print(json.dumps([recorded(tag,i) for tag,i in [('059',45),('059',32),('057',31),('057',28),('042',-1)]],
                     indent=1,allow_nan=False))
