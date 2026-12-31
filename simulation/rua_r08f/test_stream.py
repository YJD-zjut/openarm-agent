"""No generation, physics or external service. Real child and local Basalt collector."""
from io import BytesIO
from types import SimpleNamespace
import json
import time
import unittest
from r03c import program, Workspace
from .cell import Cell
from .stream import receive, discard
from .runtime import Owner


def events(src,finish='tool_calls',cid='c',name='workspace',step=1):
    def packet(delta,stop=None):
        x=dict(id='completion',model='qwen4',created=1,choices=[dict(index=0,delta=delta,finish_reason=stop)])
        if stop:x.update(usage=dict(prompt_tokens=12,completion_tokens=5,total_tokens=17))
        return b'data: '+json.dumps(x).encode()+b'\n\n'
    yield b': keep-alive\n\n'
    yield packet(dict(role='assistant'))
    yield packet(dict(tool_calls=[dict(index=0,id=cid,type='function',function=dict(name=name,arguments=''))]))
    for i in range(0,len(src),step):
        yield packet(dict(tool_calls=[dict(index=0,function=dict(arguments=src[i:i+step]))]))
    yield packet({},finish)
    yield b'data: [DONE]\n\n'


class Streaming(unittest.TestCase):
    def setUp(self):
        self.notes=[]
        self.calls=[]
        def note(kind,**data):self.notes.append(dict(kind=kind,**data))
        self.s=SimpleNamespace(event=note,readonly=False,unknown=False,diagnostic=None,saved={'v':[1,2]},
            log=SimpleNamespace(inflight=False,obs='ob',decide=lambda *a:'decision'),
            deadline=time.monotonic()+20,model_tools=[dict(function=dict(name='workspace'))],
            current=lambda:dict(id='state',locked=False),seen=set(),source='model',
            arm=SimpleNamespace(wait_seconds=0),actor=lambda cid,n,a:self.actor(n,a),
            feedback=lambda cid,r:r)
        self.addCleanup(discard,self.s)

    def actor(self,k,a):
        self.calls.append((k,a))
        return dict(status='read',x=42)

    def cell(self,src,**kw):
        c=self.s.pending_cell=Cell('c',self.s.saved,self.s.deadline,self.s.event,**kw)
        a=dict(key='x',code=src)
        for ch in json.dumps(a):c.feed(ch)
        return c,a

    def test_sse_through_native_owner_workspace(self):
        a=dict(key='x',code="q=2\nr=call('read_body_state')\nresult=q+r['x']")
        data=list(events(json.dumps(a)))
        def raw():
            yield from data[:-2]
            self.assertEqual(self.calls,[])
            self.assertEqual(self.s.pending_cell.pending['call'],'read_body_state')
            self.assertNotIn('x',self.s.saved)
            yield from data[-2:]
        out=json.loads(receive(self.s,1,raw(),BytesIO()))
        [call]=Workspace.parse_calls(out['choices'][0],None,spatial=True)
        result=Owner('test',self.s.event).invoke(*call,lambda *a:Workspace.actor(self.s,*a),
                                     origin='program',snapshot=None)
        self.assertEqual(self.s.saved['x'],44)
        self.assertEqual(result['status'],'read')
        self.assertEqual(self.calls,[('read_body_state',{})])
        self.assertTrue(self.s.pending_cell.closed)

    def test_equivalence(self):
        for code in ["x='红色🔵'\nresult=[x, saved['v']]",
                "x=[1,\n2]\nif sum(x)==3:\n    y=3\nelse:\n    y=1\nresult=y",
                "for i in range(2):\n    saved['v'].append(i)\nresult=saved['v']",
                "x=call('read_body_state')\nresult=[x,call('read_body_state')]",
                "x=call('read_body_state'); result=x.get('x')", "out=42", ""]:
            with self.subTest(code=code):
                c,a=self.cell(code,output_alias=True)
                self.assertEqual(c.finish('c',a,self.actor),program(code,self.s.saved,self.actor,self.s.deadline,output_alias=True))
                self.assertEqual(self.s.saved['v'],[1,2])
                with self.assertRaises(ValueError):c.finish('c',a,self.actor)

    def test_bad_suffix(self):
        for suffix in ['import os','x=(1','break','_hidden=1']:
            c,a=self.cell("x=call('move')\n"+suffix)
            self.assertIn('error',c.finish('c',a,self.actor))
            self.assertFalse(self.calls)

    def test_withdraw(self):
        c,a=self.cell("x=call('move')\nresult=x")
        owner=Owner('test',self.s.event)
        self.assertTrue(owner.withdraw('c'))
        c.cancel()
        with self.assertRaises(RuntimeError):
            owner.invoke('c','workspace',a,self.actor,origin='program',snapshot=None)
        self.assertFalse(self.calls)

    def test_mismatch(self):
        c,a=self.cell("x=call('move')\nresult=x")
        with self.assertRaises(ValueError):c.finish('c',dict(a,code='result=1'),self.actor)
        self.assertFalse(self.calls)

    def test_break(self):
        c,a=self.cell("x=call('move')\nresult=call('gripper')")
        def fail(k,a):
            self.calls.append(k)
            return dict(status='unknown')
        self.assertEqual(c.finish('c',a,fail)['stop']['status'],'unknown')
        self.assertEqual(self.calls,['move'])

    def test_truncated_sse(self):
        source=list(events(json.dumps(dict(key='x',code="call('move')"))))
        with self.assertRaises(ValueError):receive(self.s,1,source[:-1],BytesIO())
        discard(self.s)
        self.assertFalse(self.calls)

    def test_native_untouched(self):
        doc=json.loads(receive(self.s,1,events('{}',name='observe'),BytesIO()))
        self.assertEqual(Workspace.parse_calls(doc['choices'][0],None,spatial=True),[('c','observe',{})])
        self.assertIsNone(getattr(self.s,'pending_cell',None))

    def test_wrong_sse_id(self):
        tokens=list(events('{}'))
        tokens.insert(3,tokens[2])
        with self.assertRaises(ValueError):receive(self.s,1,tokens,BytesIO())
