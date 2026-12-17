import unittest
from r03_recover import resume
from r03_agent import Workspace
from types import SimpleNamespace as NS
from unittest.mock import Mock
class Contract(unittest.TestCase):
 def test_missing(self):
    self.assertEqual(resume([],'q')['status'],'unknown')
    e=dict(kind='receipt',call_id='q',result=dict(execution='x',status='partial'))
    self.assertEqual(resume([e],'q')['status'],'unknown')
    self.assertEqual(resume([dict(kind='dispatch',execution='x'),e],'q')['status'],'partial')
 def test_stale(self):
    s=object.__new__(Workspace)
    s.unknown=False;s.seen=set();s.log=Mock(inflight=False)
    s.current=lambda:dict(id='new',locked=False)
    s.source='self';s.event=Mock();s.snapshot=dict(snapshot_id='b')
    s.plans={'x':dict(state='old',snapshot='a')}
    self.assertEqual(s.actor('q','execute_plan',dict(ref='x'))['status'],'not_started')
    self.assertFalse(s.actor('r','inspect_plan',dict(ref='x'))['fresh'])
