import unittest
from rua_r05.signal_results import timing


class Timing(unittest.TestCase):
    def test_pre_prefix_guess_is_not_new_in_motion_evidence(self):
        p=dict(send_ns=1,response_ns=2,ready_ns=3,source=dict(step=10,capture_ns=None))
        r=timing(p,10,100)
        self.assertEqual(r['request_interval_overlap_prefix_s'],0)
        self.assertFalse(r['ready_within_prefix'])
        self.assertFalse(r['new_capture_and_ready_within_prefix'])
        self.assertIsNone(r['source_captured_within_prefix'])
    def test_timely_late_serial_and_missing_evidence(self):
        p=dict(send_ns=30,response_ns=50,ready_ns=51,source=dict(step=20,capture_ns=20))
        self.assertTrue(timing(p,10,100)['new_capture_and_ready_within_prefix'])
        self.assertFalse(timing(dict(p,response_ns=110,ready_ns=111),10,100)['new_capture_and_ready_within_prefix'])
        serial=dict(p,send_ns=120,response_ns=130,ready_ns=131)
        self.assertEqual(timing(serial,10,100)['request_interval_overlap_prefix_s'],0)
        self.assertFalse(timing(serial,10,100)['new_capture_and_ready_within_prefix'])
        self.assertFalse(timing({},10,100)['known'])
        with self.assertRaises(ValueError):timing(dict(p,response_ns=29),10,100)
