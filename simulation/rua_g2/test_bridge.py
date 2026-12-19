"""Real loopback bridge, disposable JSON-line stub, no model and no physics."""
import json
from pathlib import Path
import socket
import subprocess
import sys
from tempfile import TemporaryDirectory
import time
from unittest import TestCase
from rua_g2.service import Native,REVISION,PROFILE
from rua_g2.episode import General

STUB = """
import json,sys
ready = %s
print(json.dumps(ready),flush=True)
for l in sys.stdin:
    x=json.loads(l)
    if x.get('disconnect'):
        break
    print(json.dumps(dict(profile=ready['profile'],capacity=32768,
        revision=ready['revision'],client_request_id=x['client_request_id'],
        model='Qwen3.5-4B',prompt_tokens=32767,available_tokens=1,token_ids=[1],
        usage=dict(prompt_tokens=32767,completion_tokens=1,total_tokens=32768),
        choices=[dict(finish_reason='stop',message=dict(role='assistant',content='ok'))])),flush=True)
"""


class Bridge(TestCase):
    def test_once(self):
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            stub=root/'stub.py'
            stub.write_text(STUB%repr(dict(profile=PROFILE,revision=REVISION,ready=True,
                                      capacity=32768,verified=32768,echo_id=True)))
            bridge=Path(__file__).resolve().parents[2]/'deploy/monitor/inference_bridge.py'
            with socket.socket() as sock:
                sock.bind(('127.0.0.1',0))
                port=sock.getsockname()[1]
            p=subprocess.Popen([sys.executable,str(bridge),'--worker',str(stub),
                '--output',tmp,'--model','stub','--port',str(port)],stderr=subprocess.DEVNULL)
            try:
                c=Native(32768,port=port,timeout=2)
                for _ in range(100):
                    if p.poll() is not None:
                        self.fail('test bridge exited')
                    try:
                        if c.request('GET','/')['alive']:break
                    except ConnectionError:time.sleep(.03)
                else:self.fail('test bridge unavailable')
                e=General('E05','place')
                wire=dict(model='qwen4',profile=PROFILE,tools=e.setup()[1],
                          messages=[dict(role='system',content=e.system)])
                r=c(wire)
                self.assertIsNone(e.failure(r))
                saved=json.loads((root/(r['bridge_request_id']+'.wire')).read_bytes())
                self.assertEqual(saved['tools'],wire['tools'])
                self.assertEqual(saved['client_request_id'],r['client_request_id'])
                self.assertEqual(e.failure(c(dict(wire,disconnect=True))),'delivery_unknown')
                self.assertEqual(len(list(root.glob('*.wire'))),2)
                self.assertEqual(len(list(root.glob('*.response'))),1)
            finally:
                p.terminate()
                p.wait(timeout=5)
