import unittest
from rua_r05.ack_context import enrich


class Report(unittest.TestCase):
    def test_report_does_not_resolve_unknown(self):
        result=dict(status='unknown',reason='ValueError',execution='x')
        report=dict(execution='x',reported_first='payload collision',
                    reported_status='unknown',received_digest='digest',
                    verification_error=dict(type='ValueError',message='inconsistent evidence'))
        r=enrich(result,report)
        self.assertEqual(r['status'],'unknown')
        self.assertIsNone(r['unverified_backend_report']['stop_confirmed'])
        self.assertFalse(r['unverified_backend_report']['execution_permission'])
        self.assertEqual(result,dict(status='unknown',reason='ValueError',execution='x'))
        r['unverified_backend_report']['evidence']['verification_error']['message']='different'
        self.assertEqual(report['verification_error']['message'],'inconsistent evidence')
        for other in (dict(result,execution='y'),dict(status='read'),dict(result,status='motion_completed')):
            self.assertIs(enrich(other,report),other)
