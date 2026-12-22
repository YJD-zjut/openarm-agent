import unittest,json
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock
from rua_r05.endpoint_probe import run

class Probe(unittest.TestCase):
    def setUp(self):
        temp=TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.out=Path(temp.name)/'output'
        raw=b'{}'
        self.rows=[(dict(tag='test',sha=sha256(raw).hexdigest(),prompt=50,limit=10),raw)]
        self.reply=dict(usage=dict(prompt_tokens=50,completion_tokens=4,total_tokens=54),
               choices=[dict(finish_reason='tool_calls',message=dict(tool_calls=[dict(name='move')]))])
    def test_archive_and_no_resubmit(self):
        send=Mock(return_value=(200,json.dumps(self.reply).encode()))
        run(self.rows,self.out,send)
        self.assertEqual(json.loads((self.out/'test.json').read_text())['calls'],[dict(name='move')])
        with self.assertRaises(FileExistsError):run(self.rows,self.out,send)
        send.assert_called_once()
    def test_no_dispatch_drift(self):
        send=Mock()
        with self.assertRaises(ValueError):run([(self.rows[0][0],b'other')],self.out,send)
        send.assert_not_called()
    def test_stop_preserve_accounting_failure(self):
        self.reply['usage']['total_tokens']=59
        send=Mock(return_value=(200,json.dumps(self.reply).encode()))
        with self.assertRaises(ValueError):run(self.rows*2,self.out,send)
        send.assert_called_once()
        self.assertTrue((self.out/'test.response').exists())
