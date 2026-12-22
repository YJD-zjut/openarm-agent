from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from rua_r05.preview_history import prepare, extract, exchanges, SOURCE
from rua_r05.memory import Memory


def sample():
    return [('execute_plan',{},dict(status='motion_completed',prior_snapshot='historical',
             body=dict(id='b',eef=[1,2,3])), 'a'),
            ('preview_move',dict(x=123),dict(status='not_started',reason='observe for current depth'),'b'),
            ('observe',{},dict(status='read',body=dict(id='b'),snapshot_id='s'),'c'),
            ('preview_move',dict(x=123),dict(status='read',state='b',snapshot='s',args=dict(x=123)),'d')]


class History(unittest.TestCase):
    def test_mismatched_evidence(self):
        for i, field, value in [(0,'prior_snapshot','current'), (2,'snapshot_id','other'),
                                (3,'state','other'),(3,'args',dict(x=124)),(1,'status','unknown')]:
            rows=sample()
            rows[i][2][field]=value
            with self.assertRaises(ValueError):
                extract(rows)

    def test_source_digest(self):
        with tempfile.TemporaryDirectory() as d:
            src=Path(d)/SOURCE
            src.mkdir()
            (src/'20.wire').write_text('{}')
            with self.assertRaisesRegex(ValueError,'digest'):
                exchanges(src)

    @patch('rua_r05.preview_history.exchanges',return_value=sample())
    def test_independent_arms_no_target_leak_or_overwrite(self,unused):
        with tempfile.TemporaryDirectory() as d:
            rows={}
            for treatment in ['empty','raw','conditional']:
                path=Path(d)/treatment
                prepare(None,path,treatment)
                with self.assertRaises(FileExistsError):
                    prepare(None,path,treatment)
                self.assertNotIn('123',path.read_text())
                self.assertNotIn('eef',path.read_text())
                rows[treatment]=Memory(path).query('preview',{'prior_snapshot':'current'})['results']
            self.assertFalse(rows['empty'])
            raw,cond=rows['raw'][0],rows['conditional'][0]
            self.assertEqual(raw['record']['value']['content']['excerpt'],
                             cond['record']['value']['content']['excerpt'])
            self.assertEqual(raw['condition_comparison']['prior_snapshot'],'unknown')
            self.assertEqual(cond['condition_comparison']['prior_snapshot'],'different')
            self.assertEqual(cond['learning_eligibility'],'not established')

    @unittest.skipUnless((Path('runs')/SOURCE/'23.wire').exists(),'local original not mounted')
    def test_real_observation_matches_and_arguments_equal(self):
        rows=exchanges(Path('runs')/SOURCE)
        facts=extract(rows)
        self.assertEqual(facts[1]['reason'],'observe for current depth')
        self.assertTrue(facts[-1]['same_arguments'])
        self.assertTrue(facts[-1]['observed_state_matches'])
