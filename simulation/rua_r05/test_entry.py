"""Zero-integration entry validation. No service or model is invoked."""
import tempfile
from pathlib import Path
import unittest
from rua_r05.run import arguments
from r04b_tasks import Tasks
from r04b_session import Session

class Entry(unittest.TestCase):
    def test_task_is_preserved(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / 'task.txt'
            p.write_text('Move the blue cube, then inspect the result.')
            a = arguments(['--id','R05S001','--scene','R04E','--task-file',str(p)])
            self.assertEqual(a.task, p.read_text())
            self.assertTrue(issubclass(Tasks, Session))
    def test_attempt_identity_cannot_escape(self):
        with self.assertRaises(SystemExit):
            arguments(['--id','../old','--scene','R04E','--task-file','unused'])
