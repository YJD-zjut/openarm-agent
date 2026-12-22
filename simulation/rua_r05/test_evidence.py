import json
from pathlib import Path
import tempfile
import unittest
from rua_r05.evidence import inventory

class Inventory(unittest.TestCase):
    def test_unknown_is_not_zero_or_negative_supervision(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)
            (p/'1.wire').write_text('{}')
            (p/'2.wire').write_text('{}')
            (p/'1.response').write_text(json.dumps({'usage':{'total_tokens':23},'choices':[]}))
            (p/'2.response').write_text(json.dumps({'error':'delivery_unknown'}))
            r=inventory(p)
            self.assertEqual(r['known_tokens'],23)
            self.assertEqual(r['unknown_usage'],['2.response'])
            self.assertEqual(r['learning_eligibility'],'not evaluated')
            self.assertEqual(len(r['files']),4)
            self.assertEqual(r['errors'][0]['error'],'delivery_unknown')

    def test_delegated_tokens_are_visible_and_not_double_counted(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);q=p/'reviews'/'one';q.mkdir(parents=True)
            (p/'1.response').write_text(json.dumps({'usage':{'total_tokens':10},'choices':[]}))
            (q/'1.response').write_text(json.dumps({'usage':{'total_tokens':7},'choices':[]}))
            r=inventory(p)
            self.assertEqual(r['known_tokens'],10)
            self.assertEqual(r['known_tokens_including_delegation'],17)
            self.assertEqual(r['delegated_reviews'][0]['known_tokens'],7)
