import json
import os
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock
from rua_r05m.resources import record_resources


class Resources(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.journal=SimpleNamespace(identity=dict(request_id='request',run_id='run',
            worker_pid=os.getpid()),path=Path(self.temp.name))
        self.cuda=Mock()
        self.cuda.memory_stats.return_value={'allocated_bytes.all.current':123,
            'allocated_bytes.all.peak':321,'num_ooms':1}
        self.cuda.mem_get_info.return_value=(400,1000)

    def rows(self):
        return [json.loads(s) for s in (self.journal.path/'resources.jsonl').read_text().splitlines()]

    def test_identity_and_lifetime_peaks(self):
        self.assertTrue(record_resources(self.journal,'before_generate',self.cuda,'cuda'))
        self.assertTrue(record_resources(self.journal,'after_generate',self.cuda,'cuda'))
        rows=self.rows()
        self.assertEqual(rows[0]['identity'],self.journal.identity)
        self.assertEqual(rows[0]['allocator']['allocated_bytes.all.peak'],321)
        self.assertEqual(rows[1]['phase'],'after_generate')
        self.assertEqual([c[0] for c in self.cuda.method_calls],
                         ['memory_stats','mem_get_info']*2)

    def test_metric_failure_is_only_diagnostic(self):
        self.cuda.memory_stats.side_effect=RuntimeError('driver error')
        self.assertFalse(record_resources(self.journal,'generate_exception',self.cuda,'cuda'))
        self.assertEqual(self.rows()[0]['diagnostic_error'],'RuntimeError')
        self.cuda.mem_get_info.assert_not_called()

    def test_wrong_worker_does_not_read_device(self):
        self.journal.identity['worker_pid']=-1
        self.assertFalse(record_resources(self.journal,'before_generate',self.cuda,'cuda'))
        self.cuda.memory_stats.assert_not_called()

    def test_write_failure_does_not_replace_model_error(self):
        self.journal.path=Path(self.temp.name)/'missing'
        self.assertFalse(record_resources(self.journal,'generate_exception',self.cuda,'cuda'))


if __name__=='__main__':unittest.main()
