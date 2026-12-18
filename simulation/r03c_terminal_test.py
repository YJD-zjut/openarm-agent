import unittest,json,tempfile,time
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import patch
from r03c_terminal import Reporter,scoped
class Tests(unittest.TestCase):
    def test_closeout(self):
        p=Path('r03c_data/C22')
        e,=[json.loads(l) for l in next(p.glob('?'*32+'.jsonl')).read_bytes().splitlines() if json.loads(l)['kind']=='isolated']
        r=scoped(e['receipt'])
        self.assertEqual(r['step_scope'],dict(session_total=53,this_dispatch=4))
        m=json.loads((p/'20.response').read_bytes())['choices'][0]['message']
        ms=[m,dict(role='tool',tool_call_id=m['tool_calls'][0]['id'],content=json.dumps(r))]
        with tempfile.TemporaryDirectory() as d,patch('r03c_terminal.count',return_value=10),patch('r03c_terminal.send_http') as send:
            s=NS(unknown=False,log=NS(inflight=False),arm=NS(run=Path(d)),event=lambda *a,**k:None,
                 trial_tokens=320000,delivery=lambda *a:None,prepare_context=lambda p,n:p,text_call=lambda t:False)
            def run():return Reporter.closeout(s,ms,0,time.monotonic()+30)
            s.unknown=True
            with self.assertRaises(RuntimeError):run()
            s.unknown=False
            s.trial_tokens=100
            with self.assertRaises(RuntimeError):run()
            send.assert_not_called()
            s.trial_tokens=320000
            response=dict(model='qwen4',usage=dict(prompt_tokens=10,completion_tokens=1,total_tokens=11))
            def make(c):send.return_value=(200,json.dumps(dict(response,choices=[c])).encode())
            make(dict(finish_reason='tool_calls',message=m))
            with self.assertRaisesRegex(RuntimeError,'no valid report'):run()
            make(dict(finish_reason='stop',message=dict(role='assistant',content='unknown')))
            with self.assertRaisesRegex(RuntimeError,'already used'):run()
            s.decision_slots=26
            (Path(d)/'21.response').read_bytes()
            self.assertEqual(run(),'unknown')
            self.assertTrue((Path(d)/'27.response').exists())
            self.assertNotIn('tools',json.loads(send.call_args.args[0]))
