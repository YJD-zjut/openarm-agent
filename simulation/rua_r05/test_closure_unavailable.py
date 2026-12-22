from types import SimpleNamespace
from unittest.mock import patch
import unittest
from r03b_keep import Kept


class OptionalHistory(unittest.TestCase):
    def test_missing_and_invalid_records_do_not_terminate_or_dispatch(self):
        for error in (FileNotFoundError('absent'),ValueError('ambiguous'),KeyError('receipt')):
            s=object.__new__(Kept)
            s.source='self';s.diagnostic=False;s.variant='conditional';s.seen=set();s.unknown=False
            s.log=SimpleNamespace(inflight=False,obs='o',decide=lambda *a:None)
            s.current=lambda:dict(id='s')
            s.feedback=lambda cid,r:r
            with patch('r03b_keep.effects',side_effect=error):
                r=s.actor('c','closure_history',{})
            self.assertEqual(r['status'],'not_started')
            self.assertFalse(r['dispatched'])
            self.assertFalse(s.unknown)
            self.assertIn('c',s.seen)

    def test_valid_history_preserved(self):
        s=object.__new__(Kept)
        s.source='self';s.diagnostic=False;s.variant='conditional';s.seen=set();s.unknown=False
        s.log=SimpleNamespace(inflight=False,obs='o',decide=lambda *a:None)
        s.current=lambda:dict(id='s');s.feedback=lambda cid,r:r
        with patch('r03b_keep.effects',return_value=[{'execution':'old'}]):
            r=s.actor('c','closure_history',{})
        self.assertEqual(r['records'],[{'execution':'old'}])
        self.assertIn('scope',r)
