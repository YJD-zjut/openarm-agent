"""Isolated child parity. No device or server."""
from io import BytesIO
import json
from time import monotonic
from types import SimpleNamespace as NS
import unittest
from r03c import program, Workspace
from .cell import Cell
from .test_stream import events
from .stream import receive, discard
from .runtime import Owner


class Expression(unittest.TestCase):
    def pair(self,code,reply=None,echo=True):
        result=[]
        for live in (False,True):
            calls=[]
            def invoke(name,args):
                calls.append((name,args))
                return dict(status='read',gap=.029) if reply is None else reply
            opts=dict(output_alias=True,echo_value=echo)
            if live:
                c=Cell('test',{},monotonic()+10,lambda *a,**k:None,**opts)
                self.addCleanup(c.cancel)
                args=dict(key='x',code=code)
                for ch in json.dumps(args):c.feed(ch)
                self.assertFalse(calls)
                val=c.finish('test',args,invoke)
            else:
                val=program(code,{},invoke,monotonic()+10,**opts)
            result.append((val,calls))
        self.assertEqual(*result)
        return result[0]

    def test_actual_style_and_no_reissue(self):
        r,w=self.pair('r = call("move", frame="world", xyz_m=[-0.09,-0.03,0.12], yaw_world_rad=0)\nr')
        self.assertEqual(r,dict(result=dict(status='read',gap=.029)))
        self.assertEqual(len(w),1)
        r,w=self.pair('call("one")\ncall("two")\n# the end\n')
        self.assertEqual([a[0] for a in w],['one','two'])
        self.assertAlmostEqual(r['result']['gap'],.029)

    def test_prior_contract_and_last_statement(self):
        for code,value in [('result = 0\n42',0),('result=None\n42',None),('out = 2\n42',2),
                           ('3\nx=1',None),('r=1\nif r:\n    2',None),
                           ('r=7\n{"x": r}',{'x':7}),('x=0\nx',0),('False',False)]:
            with self.subTest(code=code):
                self.assertEqual(self.pair(code),(dict(result=value),[]))
        self.assertEqual(self.pair('4',echo=False),(dict(result=None),[]))

    def test_bad_suffix_never_admitted(self):
        for suffix in ('import os','_echo','obj.__class__'):
            end,w=self.pair('call("move")\n'+suffix)
            self.assertEqual(w,[])
            self.assertIn('error',end)

    def test_interruption_keeps_priority(self):
        interrupted=dict(status='interrupted',execution='bound')
        r,w=self.pair('r=call("one")\ncall("two")\nr',interrupted)
        self.assertEqual(w,[('one',{})])
        self.assertEqual(r,dict(error='subcall halted',stop=interrupted))

    def test_real_stream_and_serial_actor(self):
        for live in (True,False):
            delegated=[]
            def on_call(cid,tool,args):
                delegated.append(tool)
                return dict(status='read',sample=1.5)
            s=NS(event=lambda *a,**kw:None,readonly=False,unknown=False,diagnostic=None,saved={},
                arm=NS(wait_seconds=0),log=NS(inflight=False,obs='ob',decide=lambda *a:'decision'),
                deadline=monotonic()+10,model_tools=[dict(function=dict(name='workspace'))],
                current=lambda:dict(id='state',locked=False),seen=set(),source='test',
                actor=on_call,feedback=lambda cid,r:r,echo_value=True)
            self.addCleanup(discard,s)
            a=dict(key='x',code='r=call("read_body_state")\n{"from_child":r.get("sample")}')
            if live:
                reply=json.loads(receive(s,1,events(json.dumps(a)),BytesIO()))
                [c]=Workspace.parse_calls(reply['choices'][0],None,spatial=True)
                self.assertNotIn('x',s.saved)
            else:
                c='c','workspace',a
            got=Owner('isolated',s.event).invoke(*c,lambda *args:Workspace.actor(s,*args),
                origin='program',snapshot=None)
            self.assertEqual(s.saved['x'],{'from_child':1.5})
            self.assertEqual(s.saved['x'],got['output']['result'])
            self.assertEqual(delegated,['read_body_state'])

    def test_compound_expression_waits_and_is_not_repeated(self):
        r,w=self.pair('x=[]\nx.append(call("one")["gap"])\nx')
        self.assertEqual((r,w),({'result':[.029]},[('one',{})]))
        r,w=self.pair('call("one")\n# Still invalid\nimport os')
        self.assertEqual(w,[])
        self.assertIn('error',r)
        for code in ['r=call("one")\nresult=5\ncall("two")',
                     'r=call("one")\nout=5\ncall("two")']:
            r,w=self.pair(code)
            self.assertEqual(w,[('one',{}),('two',{})])
            self.assertEqual(r,dict(result=5))

    def test_cannot_inherit_earlier_chunk_expression(self):
        self.assertEqual(self.pair('9\n# comment\nr=0\n'),({'result':None},[]))
        self.assertEqual(self.pair('r=1\nif r:\n    r=2\nr'),({'result':2},[]))
