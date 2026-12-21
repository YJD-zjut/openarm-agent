import json,unittest,time,tempfile
from unittest.mock import patch
from pathlib import Path
from types import SimpleNamespace
from r04b_refresh import Refresh
from r04b_session import Session
from r03f_evidence import root
from r01_a11 import _trial_loop

def original(i):
    return json.loads((root/'R04S151'/f'{i}.response').read_bytes())['choices'][0]

def parse(c,snapshot=None,*,spatial=True):
    return Refresh.__new__(Refresh).parse_calls(c,snapshot,spatial=spatial)

class Test(unittest.TestCase):
    def test_control(self):
        for i in (6,23,53):
            self.assertTrue(all(k=='invalid_batch' for _,k,_ in parse(original(i))))
        c=original(24)
        self.assertTrue(all(k=='invalid_batch' for _,k,_ in Session.__new__(Session).parse_calls(c,None,spatial=True)))
        for name in ('move','workspace','past_view','detail','surface_point','observe','maintain_pose'):
            c['message']['tool_calls'][0]['function']['name']=name
            self.assertTrue(all(k=='invalid_batch' for _,k,_ in parse(c)))
        c=original(24)
        c['message']['tool_calls'][1]['function']['arguments']='{"index":1}'
        self.assertTrue(all(k=='invalid_batch' for _,k,_ in parse(c)))
        c=original(24)
        c['message']['tool_calls'][1]['id']=c['message']['tool_calls'][0]['id']
        self.assertRaises(ValueError,parse,c)

    def test_loop(self):
        for reverse in (False,True):
            c=original(24)
            if reverse:c['message']['tool_calls'].reverse()
            calls=c['message']['tool_calls']
            self.assertEqual([x[1] for x in parse(c)],[v['function']['name'] for v in calls])
            out=dict(model='qwen4',usage={'completion_tokens':2},choices=[c])
            seen=[]
            with tempfile.TemporaryDirectory() as tmp:
                s=SimpleNamespace(snapshot=None,arm=SimpleNamespace(run=Path(tmp),wait_seconds=0),
                    spatial_reads=True,parse_calls=parse,readonly=False,window46=True,unknown=False,
                    defer_refresh_image=True,delivery=lambda *a:None,event=lambda *a,**kw:None,
                    actor=lambda i,n,a:seen.append((i,n)) or dict(status='read'))
                def send(raw,*args):
                    if not seen:return 200,json.dumps(out).encode()
                    msgs=json.loads(raw)['messages']
                    self.assertEqual([m['role'] for m in msgs[-4:]],['assistant','tool','tool','user'])
                    self.assertEqual([m['tool_call_id'] for m in msgs[-3:-1]],[t['id'] for t in calls])
                    self.assertEqual(msgs[-1]['content'],'frame')
                    return 200,b'{"model":"qwen4","usage":{"completion_tokens":2},"choices":[{"finish_reason":"stop","message":{"role":"assistant","content":"end"}}]}'
                with patch('r01_a11.send_http',send),patch('r01_a11.count',return_value=10),patch('r01_a11.usage',return_value=12),patch('r01_a11.compact',lambda x:x),patch('r01_a11.view',return_value=dict(role='user',content='frame')):
                    self.assertEqual(_trial_loop(s,[],time.monotonic()+60,None,iter(()),slots=2),'end')
                self.assertEqual(seen,[(v['id'],v['function']['name']) for v in calls])
