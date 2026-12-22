"""Local synthetic workers only. Diagnostics, no inference or physical execution."""
import json
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import unittest

from rua_r05m import bridge_test


class Startup(unittest.TestCase):
    def test_bad_ready_and_port_busy_reap_their_own_worker(self):
        for case in ("busy","bad_ready"):
            with self.subTest(case=case), tempfile.TemporaryDirectory() as tmp, socket.socket() as busy:
                busy.bind(("127.0.0.1",0))
                busy.listen()
                p=Path(tmp)
                output=p/"service"
                fake=p/"stub.py"
                ready="NOT JSON" if case=="bad_ready" else json.dumps(dict(ready=True,revision="stub"))
                fake.write_text("import time\nprint("+repr(ready)+",flush=True)\ntime.sleep(15)\n")
                cp=subprocess.run([sys.executable,"-m","rua_r05m.bridge","--worker",str(fake),
                    "--model","synthetic","--output",str(output),"--service","cpu-only","--gpu","none",
                    "--port",str(busy.getsockname()[1])],capture_output=True,text=True,timeout=9)
                self.assertNotEqual(cp.returncode,0)
                self.assertIn("Address already in use" if case=="busy" else "JSONDecodeError",cp.stderr)
                pid=json.loads((output/"pid.json").read_bytes())["worker"]
                self.assertFalse(Path("/proc",str(pid)).exists())
                print("expected startup failure",case,"dedicated worker absent",pid)


class Lifecycle(bridge_test.BridgeTests):
    def test_health_binding_and_retrieval_after_lost_client(self):
        status,health=self.call("/")
        self.assertEqual(status,200)
        deployment=health["deployment"]
        pid=json.loads((self.p/"service/pid.json").read_bytes())
        self.assertEqual(deployment,dict(worker_pid=pid["worker"],gpu="none",
                        model_revision="synthetic-test-only",service_id="synthetic-test"))
        code,accepted=self.submit("request1","normal")
        self.assertEqual(code,202)
        # Independent GET. No inference POST to recover a terminal reply.
        terminal=self.terminal("request1")
        self.assertEqual(terminal["identity"],accepted["identity"])
        self.assertEqual(terminal["response"]["bridge_request_id"],accepted["identity"]["bridge_id"])
        self.assertEqual(self.call("/requests/request1")[1]["response"],terminal["response"])
        self.assertEqual(self.submit("request1","normal")[0],409)
        self.assertEqual(self.call("/cancel",{"request_id":"request1"})[0],409)
        self.assertEqual(len(list((self.p/"service").glob("*.wire.json"))),1)
        self.assertTrue(self.call("/")[1]["alive"])


if __name__=="__main__":
    unittest.main()
