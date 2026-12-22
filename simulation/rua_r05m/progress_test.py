import json,tempfile,unittest
from pathlib import Path
from rua_r05m.progress import RequestProgress
class ProgressTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.identity=dict(request_id='a',run_id='r',bridge_id='b',worker_pid=123,model_revision='fixed',service_id='s',gpu=0)
        self.p=RequestProgress(self.tmp.name,self.identity)
    def test_growth_retains_partial_and_does_not_cancel(self):
        self.p.prepared(10)
        self.p.generated([42]);self.p.generated([42,43]);self.p.generated([42,43])
        self.assertFalse(self.p.cancelled())
        events=list(map(json.loads,(self.p.path/'events.jsonl').read_text().splitlines()))
        self.assertEqual([e['phase'] for e in events],['submitted','prefill_started','first_token','decode'])
        self.assertTrue(all(e['identity']==self.identity for e in events))
        self.assertEqual(len((self.p.path/'tokens.jsonl').read_text().splitlines()),2)
    def test_other_request_cancel_is_rejected(self):
        (self.p.path/'cancel.json').write_text(json.dumps(dict(request_id='different',cancel=True)))
        with self.assertRaises(ValueError):self.p.cancelled()
    def test_cancel_and_terminal_no_late_overwrite(self):
        (self.p.path/'cancel.json').write_text(json.dumps(dict(request_id='a',cancel=True)))
        self.assertTrue(self.p.cancelled());self.p.finish('cancelled',resource_released=False)
        with self.assertRaises(ValueError):self.p.finish('completed')
        with self.assertRaises(FileExistsError):RequestProgress(self.tmp.name,self.identity)
    def test_nonmonotonic_tokens_refused(self):
        self.p.prepared(1);self.p.generated([1,2])
        with self.assertRaises(ValueError):self.p.generated([1,3])
if __name__=='__main__':unittest.main()
