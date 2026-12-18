import json,unittest,tempfile
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import patch
from r01_a11 import _trial_loop
from r03f_open import OpenTrial

class OpenTest(unittest.TestCase):
    def test_open(self):
        with tempfile.TemporaryDirectory() as d,patch('r01_a11.count',return_value=15000) as count,patch('r01_a11.send_http') as send:
            s=NS(open_simulation=True,trial_tokens=None,arm=NS(run=Path(d),wait_seconds=1),readonly=False,
                 event=lambda *a,**k:None,delivery=lambda *a:None,snapshot={},unknown=False,window46=False,
                 parse_calls=lambda *a,**k:[('id','read_body_state',{})],actor=lambda *a:dict(status='read'))
            def respond(raw,left):
                self.assertTrue(json.loads(raw)['tools'])
                stop=send.call_count==30
                msg=dict(role='assistant',content='done' if stop else '',tool_calls=[] if stop else [dict(id='id')])
                out=dict(model='qwen4',choices=[dict(message=msg,finish_reason='stop' if stop else 'tool_calls')],
                         usage=dict(prompt_tokens=15000,completion_tokens=1,total_tokens=15001))
                return 200,json.dumps(out).encode()
            send.side_effect=respond
            def run():return _trial_loop(s,[],float('inf'),None,iter(()),slots=OpenTrial.decision_slots)
            self.assertEqual(run(),'done')
            self.assertEqual(send.call_count,30)
            count.return_value=28673
            with self.assertRaisesRegex(RuntimeError,'token reservation'):run()
            self.assertEqual(send.call_count,30)
            s.open_simulation=False
            with self.assertRaises(ValueError):run()
