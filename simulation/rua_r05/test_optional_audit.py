import json,tempfile,unittest
from pathlib import Path
from rua_r05.optional_audit import audit

class Uptake(unittest.TestCase):
    def test_offered_not_selected_and_pending_not_failed(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)
            w=dict(tools=[dict(function=dict(name='query_memory'))],messages=[])
            (p/'1.wire').write_text(json.dumps(w))
            (p/'1.response').write_text(json.dumps(dict(choices=[dict(message=dict(content='Done'))])))
            (p/'2.wire').write_text(json.dumps(w))
            r=audit(p)
            self.assertEqual(r['selected_calls'],0)
            self.assertEqual(r['turns'][0]['offered'],['query_memory'])
            self.assertFalse(r['turns'][1]['response_available'])
    def test_unoffered_selection_is_visible_not_executed_claim(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);(p/'1.wire').write_text('{"tools":[]}')
            (p/'1.response').write_text(json.dumps(dict(choices=[dict(message=dict(tool_calls=[
                dict(id='a',function=dict(name='query_memory',arguments='{}'))]))])))
            r=audit(p)
            self.assertFalse(r['turns'][0]['calls'][0]['offered'])
            self.assertNotIn('executed',r['turns'][0]['calls'][0])
