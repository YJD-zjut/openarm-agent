import unittest
from collections import Counter
from rua_r05.signal_trial import TASK,CASES
from r04a_watch import decode,SAMPLES
from r04_duplex import CUE_TASK


class Signal(unittest.TestCase):
    def test_matched_no_prescribed_action(self):
        self.assertEqual(Counter(CASES.values()),Counter((c,m) for c in ('cue','other','same') for m in ('live','serial')))
        self.assertIn('step 20',TASK)
        self.assertIn(20,SAMPLES)
        self.assertNotIn('review_at',TASK)
        self.assertNotIn('shift_world',TASK)
        self.assertIn('Yellow means negative world X. Red means positive world X.',TASK)
        self.assertIn('Ignore printed packaging',CUE_TASK)

    def test_pending_is_not_a_commit(self):
        self.assertEqual(decode(('id','review_at',dict(step=20,pending_m=[-.03,0,0])))[0],'review')
        self.assertEqual(decode(None)[0],'abstain')
        self.assertEqual(decode(('id','cancel_transfer',{}))[0],'cancel')
        with self.assertRaises(ValueError):
            decode(('id','review_at',dict(step=18)))
