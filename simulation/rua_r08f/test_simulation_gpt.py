"""No credentials, no gateway calls, no simulator."""
from io import BytesIO
from pathlib import Path
import json
import unittest

from .simulation_gpt import MODEL,account,adapt,BUDGET
from .desktop import local_actor
from .gpt_link import check_request
from .stream import _collect
from .test_stream import events


class Protocol(unittest.TestCase):
    def test_tools(self):
        a=local_actor('samples','receipts','seeded',workspace='coder')
        _,tools,task,_=a.setup()
        src=dict(model='qwen4',profile=a.profile,stream=True,temperature=0,reasoning_effort='low',
                 tools=tools,messages=[dict(role='user',content=task,reasoning_content='test')])
        wire,_=adapt(src,0)
        self.assertNotIn('reasoning_content',wire['messages'][0])
        self.assertNotIn('temperature',wire)
        self.assertNotIn('profile',wire)
        self.assertEqual(wire['model'],MODEL)
        self.assertIsNone(adapt(src,BUDGET)[0])
        bad=dict(wire,messages=[dict(role='user',content='/home/example/private')])
        with self.assertRaises(ValueError):
            check_request(bad)

    def test_separate_usage_and_identity(self):
        raw=list(events('{"code":"2+3"}'))
        raw=[x.replace(b'qwen4',MODEL.encode()) for x in raw]
        a=json.loads(raw[-2][5:])
        u=dict(id=a['id'],choices=[],model=MODEL,created=1,usage=a.pop('usage'))
        def line(x):return b'data: '+json.dumps(x).encode()+b'\n'
        packets=[*raw[:-2],line(a),line(u),raw[-1]]
        data,calls,desc=_collect(packets,BytesIO(),lambda v:None,model=MODEL)
        self.assertTrue(desc['separate_usage'])
        self.assertEqual(calls[0]['function']['arguments'],'{"code":"2+3"}')
        account(json.loads(data))
        for alt in [[],[line(u)]*2,[line(dict(u,id='other'))],[line(dict(u,model='other'))]]:
            with self.assertRaises(ValueError):
                _collect([*packets[:-2],*alt,raw[-1]],BytesIO(),lambda v:None,model=MODEL)

    def test_missing_accounting(self):
        with self.assertRaises(ValueError):
            account(dict(model=MODEL,usage=dict(prompt_tokens=62,completion_tokens=22,total_tokens=19)))
