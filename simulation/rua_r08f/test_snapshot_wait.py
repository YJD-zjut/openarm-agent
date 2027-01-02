from types import SimpleNamespace as NS
from unittest import TestCase
from unittest.mock import patch
import numpy as np
from model import axes,K
from r04a_arguments import NotStarted
from .support_map import ORIGIN
from .snapshot_wait import WaitingClock,changed


class OnDemand(TestCase):
    def setUp(self):
        T=np.eye(4)
        T[:3,:3]=axes@np.diag([1.,-1.,-1.])
        T[:3,3]=ORIGIN+.6*axes[:,2]
        self.T=T
        self.z=np.full((K['d415']['height'],K['d415']['width']),.6)
        self.later=self.z.copy()
        self.old=(None,self.z,T)
        self.new=(None,self.later,T)
        self.xy=ORIGIN[:2]
        self.params=dict(snapshot_id='old',x_m=float(self.xy[0]),y_m=float(self.xy[1]),after_operation=0)
        self.events=[]
        self.time=0
        self.calls=[]
        self.d=NS(time=2.,qpos=np.zeros(1),qvel=np.zeros(1),ctrl=np.ones(1))
        s=self.sim=NS(d=self.d,frames={'d415':self.old},snap='old',stamp='old',targets={'target':3},
                      previews={'preview':1},plans={'plan':2},ops=[],stages=[],locked=False,
                      region=None,current=self.current,get_robot_snapshot=self.measure)
        self.c=NS(sim=s,owner=NS(isolated=False,busy=False,calls={}),terminal=None,active=None,
                  actor=NS(writes={'place_on_support'}),emit=lambda event,**kw:self.events.append((event,kw)))
        self.clock=WaitingClock(self.c,now=lambda:self.time)
        self.clock.possible=True
        self.clock.after(1,'get_robot_snapshot',{'id':'read','value':dict(snapshot_id='old',
                         operation_number=0,tcp_pose={'T_base_tcp':np.eye(4)},clock=dict(sample_s=2.))})

    def current(self,key):
        if not key or key!=self.sim.snap or key!=self.sim.stamp:raise ValueError('stale_snapshot')

    def measure(self):
        self.sim.snap=self.sim.stamp='fresh'
        self.sim.frames['d415']=self.new
        return dict(snapshot_id='fresh',tcp_pose={'T_base_tcp':np.eye(4)})

    def wait(self):
        self.assertFalse(self.clock.active)
        self.assertEqual(self.sim.snap,'old')
        self.clock.before_request(2)
        self.assertTrue(self.clock.active)
        self.assertFalse(self.sim.snap or self.sim.targets or self.sim.previews or self.sim.plans)
        self.time+=221005000
        def advance(c,n):self.d.time+=n*.001
        with patch('rua_r08f.idle_clock.step_idle',advance):
            self.clock.tick(final=True)
        self.assertEqual(self.clock.elapsed_ms,221)
        self.assertAlmostEqual(self.d.time,2.221)

    def call(self,name,args):
        def handler(s,name,proposal,events):
            self.calls.append(proposal)
            return dict(status='completed')
        self.clock.check(name,args)
        self.c.owner.calls={'act':'committed'}
        self.c.owner.busy=True
        self.c.active=dict(cid='act',tool=name,args=args,start_s=self.d.time,operation=1) if name=='place_on_support' else None
        try:
            return self.clock.dispatch(self.sim,name,args,{},handler)
        finally:
            self.c.owner.busy=False

    def test_absolute_xy_and_command_identity(self):
        self.wait()
        for k in ('placement_probes','check_placement','place_on_support'):
            v=self.call(k,self.params)
            self.assertEqual(v['remeasurement']['previous'],'old')
            self.assertEqual(self.calls[-1],dict(self.params,snapshot_id='fresh'))
        self.assertEqual(self.c.active['requested']['snapshot_id'],'old')
        self.assertEqual(self.c.active['args']['snapshot_id'],'fresh')
        self.assertEqual([e['new_exposure'] for k,e in self.events if k=='photo_rechecked'],[True,False,False])

    def test_expired_handles_and_unrelated_epochs(self):
        self.wait()
        for name,kw in [('select_contact',{'snapshot_id':'old'}),('execute_pose',{'plan_id':'plan'}),
                        ('execute_grasp_attempt',{'preview_id':'preview'}),('inspect_scene',{}),
                        ('place_on_support',dict(self.params,after_operation=4)),
                        ('place_on_support',dict(self.params,snapshot_id='unrelated'))]:
            with self.assertRaises(NotStarted):self.clock.check(name,kw)
        self.clock.check('get_robot_snapshot',{})
        self.clock.check('review_snapshot',{'snapshot_id':'old'})
        self.measure()
        self.clock.after(2,'get_robot_snapshot',dict(id='read2',value=dict(snapshot_id='fresh',
                         operation_number=0,tcp_pose={'T_base_tcp':np.eye(4)},clock=dict(sample_s=self.d.time))))
        self.assertIsNone(self.clock.expired)
        with self.assertRaises(NotStarted):self.clock.check('place_on_support',self.params)
        self.clock.check('review_snapshot',{'snapshot_id':'old'})
        args=dict(self.params,snapshot_id='fresh')
        self.assertNotIn('remeasurement',self.call('place_on_support',args))
        self.assertEqual(self.calls,[args])

    def test_same_program_is_unchanged(self):
        self.assertNotIn('remeasurement',self.call('place_on_support',self.params))
        self.assertEqual(self.calls,[self.params])
        self.assertEqual(self.sim.snap,'old')

    def test_change_requires_new_decision(self):
        self.wait()
        cy,cx=round(K['d415']['ppy']),round(K['d415']['ppx'])
        self.later[cy-25:cy+25,cx-25:cx+25]=.54
        v=self.call('place_on_support',self.params)
        self.assertEqual(v['error'],'landing_changed_while_waiting')
        self.assertFalse(self.calls or v['dispatched'])
        # An unrelated change does not revoke an independent place intent.
        xy=self.xy+.14*axes[:2,0]
        self.assertFalse(changed(self.old,self.new,xy,None)['changed'])

    def test_unknown_never_authorizes_a_refresh(self):
        self.wait()
        self.later[:]=0.
        v=self.call('place_on_support',self.params)
        self.assertIn('read_unavailable',v['error'])
        self.assertFalse(self.calls)
        with self.assertRaises(ValueError):changed(self.old,(None,self.z,np.eye(4)),self.xy,None)
        self.c.owner.isolated=True
        with self.assertRaises(RuntimeError):self.call('place_on_support',self.params)
        self.assertFalse(self.calls)

    def test_owner_required_before_expiring(self):
        self.c.owner.busy=True
        with self.assertRaises(RuntimeError):self.clock.before_request(2)
        self.assertEqual(self.sim.snap,'old')
        self.assertFalse(self.clock.active)

    def test_epoch_change_cannot_renew(self):
        self.wait()
        self.sim.ops=[{}]
        with self.assertRaises(NotStarted):self.clock.check('place_on_support',self.params)
        self.assertFalse(self.calls)
