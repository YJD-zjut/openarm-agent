"""Portable regression: a later hold must never supply a zero-step motion's input."""
import unittest
import json
from pathlib import Path
from unittest.mock import patch
from r03d_duplex_audit import reconcile

class HandoffTest(unittest.TestCase):
    def test_archived(self):
        for mode in ('D1','D2'):
            p=Path('r03c_data/C12b-'+mode)
            frames=[dict(turn=i) for i in (1,2,3)]
            with patch('r03d_duplex_audit.summarize',return_value={'frames':frames,'handoffs':[
                e for e in map(json.loads,next(p.glob('?'*32+'.jsonl')).read_bytes().splitlines()) if e['kind']=='handoff']}):
                reconcile(p)
            if mode=='D1':
                self.assertNotIn('successor',frames[1])
                self.assertIn('zero-step',frames[1]['effect'])
                self.assertFalse(frames[0]['prefix_steps_during_request'])
            else:
                self.assertEqual(len(frames[0]['prefix_steps_during_request']),31)
                self.assertEqual(frames[1]['successor']['first_step'],123)
                self.assertEqual(frames[1]['successor']['end'],129)
