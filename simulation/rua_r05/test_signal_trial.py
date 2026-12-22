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

    def test_fast_profile_matches_conditions_without_task_hints(self):
        from rua_r05.signal_trial import FAST_CASES
        self.assertEqual(Counter(FAST_CASES.values()),Counter(CASES.values()))
        self.assertFalse(set(FAST_CASES)&set(CASES))
        self.assertNotIn('reasoning',TASK)

    def test_default_wire_unchanged_and_fast_changes_only_profile(self):
        from pathlib import Path
        from unittest.mock import patch,MagicMock
        from r04a_watch import decide
        with patch('r04a_watch.np.load')as load,patch('r04a_watch.message',return_value={'role':'user','content':'actual image supplied separately'}),patch('r04a_watch.request',side_effect=lambda r,w,*a,**k:w):
            load.return_value.__enter__.return_value={}
            original=decide(Path('/unused'),1,10,None,[],TASK)
            low=decide(Path('/unused'),1,10,None,[],TASK,reasoning_effort='low')
            fast=decide(Path('/unused'),1,10,None,[],TASK,reasoning_effort='none')
        self.assertEqual(original,low)
        self.assertEqual(fast,dict(low,reasoning_effort='none'))

    def test_selected_followup_keeps_requested_profile(self):
        from unittest.mock import patch
        from r04a_watch import respond
        start=dict(call=('c1','review_at',dict(step=20)),source=dict(step=10),epoch=1,ready_ns=1)
        final=dict(call=('c2','shift_world',dict(delta_m=[.03,0,0])),source=dict(step=20),epoch=2,ready_ns=2)
        with patch('r04a_watch.decide',return_value=final)as model:
            r=respond(None,start,TASK,reasoning_effort='none')
        self.assertEqual(model.call_args.kwargs['reasoning_effort'],'none')
        self.assertEqual(r['disposition'],'shift')
