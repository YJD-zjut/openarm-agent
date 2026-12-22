"""Observation failures must not permanently suppress request diagnostics."""
import unittest
from rua_r05m.guard import diagnose_stale


class Guard(unittest.TestCase):
    def test_failed_diagnostic_remains_eligible(self):
        seen=set();state=dict(diagnostic=dict(last_observed_progress_ns=17))
        def fail(*args):raise TimeoutError('diagnostic transport only')
        with self.assertRaises(TimeoutError):
            diagnose_stale(fail,seen,'request-a',state,31,30)
        self.assertEqual(seen,set())
        calls=[]
        def receive(path,payload):
            calls.append((path,payload));return dict(captured=True)
        self.assertEqual(diagnose_stale(receive,seen,'request-a',state,33,30),dict(captured=True))
        self.assertIsNone(diagnose_stale(receive,seen,'request-a',state,99,30))
        self.assertEqual(calls,[('/diagnose',dict(request_id='request-a'))])

    def test_new_progress_or_request_has_independent_diagnostic(self):
        seen=set();calls=[]
        def receive(path,payload):calls.append((path,payload));return dict(captured=True)
        for identity,progress,age in [('a',1,1),('a',1,31),('a',2,31),('b',2,31)]:
            diagnose_stale(receive,seen,identity,dict(diagnostic=dict(last_observed_progress_ns=progress)),age,30)
        self.assertEqual([p['request_id'] for _,p in calls],['a','a','b'])
        self.assertTrue(all(path=='/diagnose' for path,_ in calls))


if __name__=='__main__':unittest.main()
