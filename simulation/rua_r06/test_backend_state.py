import io,json,unittest
from unittest.mock import patch
from urllib.error import URLError
from rua_r06.backend_state import capture


class ReadOnlyTelemetry(unittest.TestCase):
    def test_selected_facts_missing_fields_and_credentials_omitted(self):
        packet=dict(engine=dict(commit='fixture',kv='int8',api_key='CANARY_SECRET'),
                    conversation=dict(bytes=123,parked=1),live=dict(state='idle'),
                    requests=[dict(prompt='CANARY_PROMPT')],api_key='CANARY_SECRET')
        with patch('urllib.request.urlopen',return_value=io.BytesIO(json.dumps(packet).encode())) as get:
            got=capture()
        get.assert_called_once_with('http://127.0.0.1:11439/metrics',timeout=5)
        self.assertEqual(got['last_engine_conversation_report']['bytes'],123)
        self.assertIsNone(got['engine']['kv_resident'])
        self.assertNotIn('CANARY',json.dumps(got))
        self.assertLessEqual(got['started_ns'],got['returned_ns'])
    def test_unavailable_is_not_zero_or_retried(self):
        with patch('urllib.request.urlopen',side_effect=URLError('fixture')) as get:
            with self.assertRaises(URLError):capture()
        self.assertEqual(get.call_count,1)
