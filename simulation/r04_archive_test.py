"""Regression for real S84 nested unknown receipt, without a writer."""
import unittest
from unittest.mock import Mock
from types import SimpleNamespace
from copy import deepcopy
from r03b import Bound
from r03f_evidence import events

class Archive(unittest.TestCase):
    def test_nested_unknown(self):
        source=next(e['result'] for e in events('R04S84') if e['kind']=='receipt' and e['result'].get('status')=='unknown' and e['result'].get('components'))
        for receipt in (source,dict(status='unknown'),dict(status='unknown',execution='X')):
            s=object.__new__(Bound)
            s.diagnostic=dict(receipt=deepcopy(receipt),physical_stop='not established')
            s.unknown=True;s.seen=set();s.source='self';s.history=[]
            s.log=SimpleNamespace(inflight=None,obs=None,locked=True)
            s.event=Mock();s.feedback=lambda cid,r:r
            old=deepcopy(s.diagnostic)
            r=s.actor('read','last_receipt',{})
            self.assertEqual(r['record'],old)
            self.assertEqual(r['status'],'read')
            self.assertTrue(r['historical'])
            self.assertTrue(s.unknown)
            self.assertEqual(s.event.call_args.kwargs['execution'],receipt.get('execution'))
            self.assertEqual(s.event.call_args.kwargs['components'],receipt.get('components',[]))
