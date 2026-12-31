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


class Selection(unittest.TestCase):
    """OF058 trigger types using real Bound.select, never touching a writer."""
    def setUp(self):
        from rua_g2.body import Bound
        from .desktop import local_actor
        self.actor=local_actor('samples','archive','area')
        self.sim=s=Bound.__new__(Bound)
        s.snap=s.stamp='current'
        s.ops=[1,2]
        s.locked=False
        s.d=SimpleNamespace(qpos=np.zeros(18),qvel=np.zeros(18),ctrl=np.zeros(16),time=1.)
        s.scene_state=(s.d.time,s.d.qpos.tobytes(),len(s.ops))
        identity=SimpleNamespace(snapshot_id=s.snap,state_id=s.snap,camera='d435',time_s=1.,frame='base')
        s.cameras_by_id={(s.snap,'d435'):SimpleNamespace(identity=identity)}
        s.views={'d435':[]}
        s.targets={}
        self.trace=[]
        self.owner=Owner('selection',lambda *a,**kw:self.trace.append(kw))

    def run_query(self,key,snapshot):
        def dispatch(_,n,a):
            return call_or_refusal(self.actor,self.sim,n,a,dict(search=[],observations=[],calls=[]))
        return self.owner.invoke(key,'select_contact',dict(snapshot_id=snapshot,camera='d435',index=0),
                                 dispatch,origin='native',snapshot=self.sim.snap,read_only=True)

    def test_two_independent_preselection_misses(self):
        for sid,error in [('old','stale_snapshot'),('current','inconsistent_patch')]:
            r=self.run_query(sid,sid)
            self.assertEqual(r['error'],error)
            self.assertEqual(r['status'],'rejected')
            self.assertFalse(r['dispatched'] or r['executed'] or self.owner.isolated)
            self.assertFalse(self.sim.targets)
        # A synthetic return, not a real operation and not a retry.
        result=self.owner.invoke('new','execute_pose',{},lambda *a:{'status':'completed'},
                                 origin='native',snapshot='current')
        self.assertEqual(result['status'],'completed')
        self.assertEqual(len(self.sim.ops),2)

    def test_calibration_or_side_effect_still_quarantines(self):
        for fault in ('identity','calibration','encoder','target','lock'):
            with self.subTest(fault):
                self.setUp()
                def changed(*a):
                    if fault=='encoder': self.sim.d.qvel[0]=1
                    if fault=='target': self.sim.targets['new']={}
                    if fault=='lock': self.sim.locked=True
                    raise ValueError(dict(identity='identity_mismatch',
                        calibration='calibration_changed').get(fault,'inconsistent_patch'))
                self.actor.call=changed
                with self.assertRaises(ValueError):
                    self.run_query(fault,'current')
                self.assertTrue(self.owner.isolated)

    def region(self, sid):
        def request(_,tool,args):
            return call_or_refusal(self.actor,self.sim,tool,args,{})
        return self.owner.invoke('r','visible_regions',dict(snapshot_id=sid,camera='d435',box=[1,1,12,12]),
                                 request,origin='native',snapshot=self.sim.snap,read_only=True)

    def test_stale_region_before_segmentation(self):
        # OF060: a stale snapshot is rejected inside Bound.current, before
        # looking up the camera. A valid fresh query must still reach the actor.
        answer=self.region('expired')
        self.assertEqual(answer['error'],'stale_snapshot')
        self.assertFalse(answer['dispatched'] or answer['executed'] or self.owner.isolated)
        self.assertEqual(self.sim.ops,[1,2])
        self.assertEqual([x['stage'] for x in self.trace],['committed','returned'])

    def test_fresh_region_failure_still_isolates(self):
        for key in ('stale_snapshot','calibration','engine'):
            self.setUp()
            def throw(box,sid):
                raise ValueError(key)
            self.sim.cameras_by_id['current','d435'].region_evidence=throw
            with self.assertRaisesRegex(ValueError,key):
                self.region('current')
            self.assertTrue(self.owner.isolated)
