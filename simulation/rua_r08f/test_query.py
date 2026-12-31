"""OF038 regression, synthetic call results only, no process or robot."""
from types import SimpleNamespace
import unittest
import numpy as np
from rua_r08m.foundation.native import call_or_refusal
from rua_r08f.runtime import Owner


class Query(unittest.TestCase):
    def setUp(self):
        self.rows=[]
        self.owner=Owner('control',lambda *a,**kw:self.rows.append(kw))
        self.s=SimpleNamespace(snap='sid',ops=[],locked=False,d=SimpleNamespace(
            qpos=np.zeros(3),qvel=np.zeros(3),ctrl=np.zeros(3),time=.45))
        self.actor=SimpleNamespace(writes={'execute_pose'},call=self.fault)

    def fault(self,*args):
        raise ValueError('candidate_search_exhausted')

    def attempt(self, tool='prepare_grasp_preview', cid='one'):
        def dispatch(key,name,args):
            return call_or_refusal(self.actor,self.s,name,args,{})
        return self.owner.invoke(cid,tool,{},dispatch,origin='native',
                    snapshot=self.s.snap,read_only=tool not in self.actor.writes)

    def test_read_refusal_and_distinct_followup(self):
        r=self.attempt()
        self.assertEqual(r['error'],'candidate_search_exhausted')
        self.assertFalse(r['executed'] or r['dispatched'] or self.owner.isolated)
        self.actor.call=lambda *a:dict(status='completed',execution='x')
        with self.assertRaises(RuntimeError):
            self.attempt('execute_pose')
        self.assertEqual(self.attempt('execute_pose','two')['execution'],'x')
        self.assertEqual([v.get('receipt') for v in self.rows if v['stage']=='returned'],
                         ['rejected','completed'])

    def test_write_exception_and_unrelated_fault_quarantine(self):
        for tool in ('execute_pose','not_an_audited_query'):
            with self.subTest(tool):
                self.setUp()
                with self.assertRaises(ValueError):
                    self.attempt(tool)
                self.assertTrue(self.owner.isolated)
                with self.assertRaises(RuntimeError):
                    self.attempt('execute_pose','next')

    def test_no_conversion_if_state_changed_or_unexpected_exception(self):
        for field in ('ctrl','tick','ops','lock','snapshot','exception'):
            with self.subTest(field):
                self.setUp()
                def fault(s,*a):
                    if field=='ctrl': s.d.ctrl[0]=1
                    if field=='tick': s.d.time+=.001
                    if field=='ops': s.ops.append('anything')
                    if field=='snapshot': s.snap=None
                    if field=='lock': s.locked=True
                    if field=='exception': raise RuntimeError('fault')
                    return self.fault()
                self.actor.call=fault
                with self.assertRaises((ValueError,RuntimeError)):
                    self.attempt()
                self.assertTrue(self.owner.isolated)
