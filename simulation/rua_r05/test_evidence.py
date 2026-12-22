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
