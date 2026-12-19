"""No inference, simulation, environment step or external process."""
import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import Mock
import numpy as np
from rua_g.open import Open, run
from deploy.monitor.open_worker import capacity, turn, PROFILE
from rua_f.context import Context


class X(dict):
    def to(self, device):
        return self


def generate(length=15873, tokens=(1,), cap=16384, **extra):
    x = X()
    x.input_ids = NS(shape=(1,length))
    native = NS(inputs=lambda p,d:(x,'template',0),
                parse_turn=lambda *a:dict(content='ok', role='assistant'))
    net = Mock()
    net.generate.return_value = np.array([[0]*length + list(tokens)])
    out = turn(dict(profile=PROFILE, model='qwen4',tools=[], **extra), 0, native,
               NS(tokenizer=NS(decode=lambda *a,**k:'ok')),net,'cpu',None,{1:'eos'},cap)
    return out, net


class Client(Open):
    def setup(self):
        self.ids = set()
        return {}, [dict(function=dict(name='execute_robot_action',parameters={'type':'object'}))], 'task', None

    def begin(self,s,h,ev):
        return h

    def call(self,s,n,a,ev):
        return self.operation()


class Tests(unittest.TestCase):
    def test_capacity(self):
        model = NS(config=NS(text_config=NS(max_position_embeddings=65536)))
        proc = NS(tokenizer=NS(model_max_length=49152))
        self.assertEqual(capacity(model,proc,131072),49152)
        self.assertEqual(capacity(model,proc,32768),32768)
        with self.assertRaises(ValueError):
            capacity(model,proc,False)

    def test_worker(self):
        for n in (15872,15873,16383):
            out,net=generate(n)
            self.assertEqual(net.generate.call_args.kwargs['max_new_tokens'],16384-n)
            self.assertEqual(out['usage']['total_tokens'], n+1)
        out,net=generate(16384)
        net.generate.assert_not_called()
        self.assertEqual(out['error'],'context_limit')
        self.assertEqual(generate(max_tokens=512)[0]['error'],'configuration_error')
        self.assertEqual(generate(16383,[7])[0]['error'],'generation_truncated')
        self.assertEqual(generate(17000,[7]*512+[1],32768)[0]['usage']['completion_tokens'],513)

    def test_contract(self):
        prev,now=Context('E05','place'),Open('E05','place')
        a,b=prev.setup(),now.setup()
        self.assertEqual(a[:3],b[:3])
        self.assertEqual(a[3],12)
        self.assertIsNone(b[3])
        self.assertNotIn('12次',now.system)
        self.assertIn('12次',prev.system)
        with self.assertRaises(ValueError):
            Open('E06','place')

    def episode(self,reply,op=lambda:dict(status='ok')):
        with tempfile.TemporaryDirectory() as d:
            e=Client('E05','place')
            e.operation=Mock(side_effect=op)
            e.sim_class=lambda cfg:NS(run=Path(d), d=NS(time=0),close=lambda:None,locked=False)
            with contextlib.redirect_stdout(io.StringIO()):
                run('mock',model=reply,experiment=e,limit=None)
            return json.loads((Path(d)/'events.json').read_text()),e.operation.call_count

    def reply(self,d):
        self.assertNotIn('max_tokens',d)
        i=len(d['messages'])
        out=generate()[0]
        if i<60:
            out['choices']=[dict(finish_reason='tool_calls',message=dict(role='assistant',
                tool_calls=[dict(id=str(i),function=dict(name='execute_robot_action',arguments='{}'))]))]
        return out

    def test_open(self):
        e,n=self.episode(self.reply)
        self.assertEqual((n,e['termination']),(29,'stop'))
        self.assertGreater(sum(r['usage']['total_tokens'] for r in e['requests']),320000)

    def test_failures(self):
        def lost(*a):
            raise TimeoutError()
        for reply,why in [(lost,'delivery_unknown'),(lambda d:{},'profile_mismatch'),
                          (lambda d:generate(16384)[0],'context_limit'),
                          (lambda d:generate(16383,[3])[0],'generation_truncated')]:
            e,n=self.episode(reply)
            self.assertEqual((n,e['termination']),(0,why))
        for op in (lost,lambda:dict(status='unknown')):
            e,n=self.episode(self.reply,op)
            self.assertEqual((n,e['termination']),(1,'execution_unknown'))

    def test_lost_reply_does_not_prove_non_delivery(self):
        accepted = []
        def lost(d):
            accepted.append(d['profile'])
            raise TimeoutError()
        e,n=self.episode(lost)
        self.assertEqual(accepted,[PROFILE])
        self.assertEqual((n,e['termination']),(0,'delivery_unknown'))
        request,=e['requests']
        self.assertIsNone(request['delivered'])
        self.assertFalse(request['response_received'])

    def test_duplicate(self):
        e,n=self.episode(lambda d:self.reply({'messages':[]}))
        self.assertEqual((n,e['termination']),(1,'invalid_identity'))

    def test_protection(self):
        e,n=self.episode(self.reply,lambda:dict(halted=True,status='stopped'))
        self.assertEqual((n,e['termination']),(1,'safety_stop'))

    def test_accounting(self):
        def invalid(d):
            r=self.reply(d)
            r['usage']['completion_tokens']=0
            return r
        e,n=self.episode(invalid)
        self.assertEqual((n,e['termination']),(0,'accounting_error'))

    def test_fixed_contract(self):
        class Fixed(Client):
            open_cognition = False
            def setup(self):
                cfg,tools,task,_=super().setup()
                return cfg,tools,task,12
        def request(d):
            self.assertEqual(d['max_tokens'],512)
            self.assertNotIn('profile',d)
            return self.reply({'messages':[]})
        e=Fixed('E05','place')
        e.operation=Mock(return_value=dict(status='ok'))
        with tempfile.TemporaryDirectory() as d:
            e.sim_class=lambda cfg:NS(run=Path(d), d=NS(time=0),close=lambda:None,locked=False)
            with contextlib.redirect_stdout(io.StringIO()):
                run('mock',model=request,experiment=e,limit=512)
            self.assertEqual(json.loads((Path(d)/'events.json').read_text())['termination'],'budget')
            self.assertEqual(e.operation.call_count,12)
