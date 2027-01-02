"""Non-physical controls for surface tracking. Nothing calls a model or robot."""
from types import SimpleNamespace as NS
from unittest import TestCase
from unittest.mock import patch

import numpy as np
from r04a_arguments import NotStarted
from .desktop import local_actor
from .follow import FollowingArm,FIXTURES
from .steering import SteeredCell
from .target_track import SurfaceServo,table_optics,compatible
from .upstream.steering import SteeringChannel
from .upstream.frame_diff import VisualTargetTracker
from model import axes,table,K


class Optics(TestCase):
    def setUp(self):
        self.T=np.eye(4)
        self.T[:3,:3]=axes@np.diag([1.,-1.,-1.])
        self.T[:3,3]=table+axes[:,2]*1.22
        self.z=np.ones((480,640),np.float64)
        self.rgb=np.full((*self.z.shape,3),60,np.uint8)
        self.members=np.nonzero(np.pad(np.ones((30,50)),((225,225),(295,295))))
        self.top=table+axes[:,2]*.22
        self.item=dict(top=self.top.tolist(),height=.055,span=[.078,.049],rgb=[60]*3,edge=False,pixels=1500)
        self.s=SurfaceServo((self.rgb,self.z,self.T),'s',0,self.item,self.members,SteeringChannel())

    def test_table_frame_projects_back_to_pixels(self):
        k=K['d415']
        for u,v in [(0,0),(319,350),(629,475)]:
            x=self.T[:3,3]+self.T[:3,:3]@np.array([(u+.5-k['ppx'])/k['fx'],(v+.5-k['ppy'])/k['fy'],1.])
            coord=VisualTargetTracker.project_world_to_pixel(axes.T@(x-table),*table_optics(self.T))
            np.testing.assert_allclose(coord,[v,u,1.],atol=1e-9)

    def test_occlusion_invalid_and_moved_camera(self):
        for depth in (.95,0.):
            z=self.z.copy()
            z[self.members]=depth
            r=self.s.observe((self.rgb,z,self.T),'s'+str(depth),1.-depth)
            self.assertEqual(r['farther'],0)
            self.assertIsNone(self.s.proposal)
            self.assertFalse(self.s.channel.has_pending())
        with self.assertRaisesRegex(ValueError,'noncausal'):
            self.s.observe((self.rgb,self.z,self.T),'earlier',.8)
        with self.assertRaisesRegex(ValueError,'calibration'):
            self.s.observe((self.rgb,self.z,self.T+.1),'k',1.5)

    def test_reacquire_and_invalidate_ambiguous_old_area(self):
        z=self.z.copy()
        z[self.members]=1.05
        v=dict(self.item,top=(self.top+axes[:,0]*.024).tolist())
        with patch('general09.patches',return_value=[v]):
            obs=self.s.observe((self.rgb,z,self.T),'a',.1)
            self.assertEqual(obs['status'],'smooth_drift')
            self.assertEqual(self.s.proposal['frame'],'a')
        with patch('general09.patches',return_value=[v,dict(v)]):
            obs=self.s.observe((self.rgb,z,self.T),'b',.2)
            self.assertEqual(obs['status'],'invalidated')
            self.assertIsNone(self.s.proposal)
            self.assertEqual(self.s.channel.peek().kind,'target_moved')

    def test_mixed_depth_requires_both_majority_and_upstream_verdict(self):
        from .upstream.frame_diff import TrackUpdate
        self.s.rapid=True
        for n,status,want in [(750,'vanished',False),(1000,'occluded',False),(1000,'vanished',True)]:
            z=self.z.copy()
            z[self.members]=np.r_[np.full(n,1.05),np.full(100,.95),np.zeros(1400-n)]
            with patch('general09.patches',return_value=[]), patch.object(
                 self.s.tracker,'track',return_value=TrackUpdate(status,prompt='0')):
                obs=self.s.observe((self.rgb,z,self.T),'m',self.s.last['sim_s']+1 if self.s.last else 1.)
                self.assertEqual(obs['farther'],n)
                self.assertEqual(self.s.channel.has_pending(),want)
                self.assertIsNone(self.s.proposal)

    def test_no_selection_of_incompatible_target(self):
        for kw in [dict(edge=True),dict(rgb=[8,9,10]),dict(span=[.049,.049]),dict(height=.08)]:
            self.assertFalse(compatible(self.item,dict(self.item,**kw),self.s.anchor))

    def test_stale_surface_cannot_steer_and_shadow_cannot_act(self):
        a=FollowingArm()
        a.shadow=True
        a.sensor=self.s
        a.sensor.proposal=dict(at_s=1)
        a.locked=False
        a.planner=NS(payload=None,allowed=None)
        a.snap='other'
        self.assertIsNone(a.tracked_grasp_center(None))
        a.shadow=False
        with self.assertRaisesRegex(ValueError,'stale_surface'):
            a.tracked_grasp_center(None)

    def test_visual_events_retire_without_fake_user_messages(self):
        from .arm_cell import ArmCell
        c=SteeredCell.__new__(SteeredCell)
        c.channel=SteeringChannel()
        c.channel.push_reflex('target_moved','sample')
        c.notices=[]
        c.prefix=c.timeline=None
        c.pending=[]
        c.emit=lambda *a,**kw:None
        hist=[]
        with patch.object(ArmCell,'prepare',return_value={}):
            c.prepare(5,{},hist)
        self.assertFalse(c.channel.has_pending())
        self.assertEqual(hist,[])

    def test_equal_initial_exposure_and_opt_out(self):
        from copy import deepcopy
        from .fixtures import FLEX,PREFERRED,OFFSET
        from pathlib import Path
        standard=Path(__file__).with_name('code_relocate.txt').read_text().strip()
        preferred=Path(__file__).with_name('code_preferred.txt').read_text().strip()
        menus=[]
        s=NS(ops=[])
        # Keep the same surface within each comparison. When comparing the
        # integrated profiles, pin both the scene and the one changed field
        # to independent controls before comparing the remaining contract.
        north=local_actor('samples','receipts','seeded','north',workspace='coder').setup()[0]
        west=local_actor('samples','receipts','seeded','ordinary',workspace='coder').setup()[0]
        self.assertEqual({k for k in north if north[k]!=west[k]}, {'case','objects'})
        def fit(methods):
            method,=[m['function'] for m in methods if m['function']['name']=='prepare_grasp_preview']
            return method['parameters']['properties']['fit_wrist']
        def control(f):
            actor=local_actor('samples','receipts','seeded',f,workspace='coder')
            actor.setup()
            return fit(actor.tools_for(s,actor.methods))['description']
        ordinary,flex=control('ordinary'),control('flex_pair')
        self.assertNotEqual(ordinary,flex)
        for fixture in FIXTURES:
            a=local_actor('samples','receipts','seeded',fixture,workspace='coder')
            cfg,tools,task,budget=a.setup()
            methods=a.tools_for(s,a.methods)
            self.assertEqual(cfg,north if fixture=='flex_north' else west)
            normalized=deepcopy(methods)
            self.assertEqual(fit(normalized).pop('description'),flex if fixture in FLEX else ordinary)
            expected=preferred if fixture in PREFERRED else standard
            if fixture in OFFSET:
                expected=expected.replace('(0.355, -0.037)','(0.330, -0.020)')
            self.assertEqual(task,expected)
            menus.append((tools,budget,a.system,normalized))
            ok=dict(preview_id='p',track_target=False)
            a.validate_arguments(s,'execute_grasp_attempt',ok,methods)
            with self.assertRaises(NotStarted):
                a.validate_arguments(s,'execute_grasp_attempt',dict(ok,track_target='false'),methods)
        self.assertTrue(all(m==menus[0] for m in menus))


class Reframe(TestCase):
    def setUp(self):
        from unittest.mock import Mock
        a=self.a=FollowingArm()
        a.recenter=True
        a.shadow=a.locked=False
        a.active=('bound',None)
        a.focus=dict(top=[.323,.024,.38],span=[.055,.078],edge=False)
        a.rebinding=dict(evidence_id='obs')
        a.reframing=None
        a.sensor=NS(initial=[.295,.024,.379],channel=SteeringChannel(),
                    proposal=dict(item=a.focus,frame='obs'))
        a.views={'d435':[dict(a.focus,edge=True)]}
        a.current=Mock()
        a.ops=[dict(attempt_id='A')]
        a.control_event=Mock()
        a.d=NS(time=.7,ctrl=np.full(16,.044),qpos=np.zeros(17))
        a.m=NS(actuator_ctrlrange=np.full((16,2),.044))
        a.planner=NS(allowed=None,payload=None,ik=Mock(return_value=np.ones(7)))
        a.move=Mock()
        a.projection=lambda v,tcp: np.array([[-40+3500*tcp[0,3],40]])
        f=patch('rua_r08f.follow.fk',return_value=np.eye(4))
        f.start()
        self.addCleanup(f.stop)

    def test_one_checked_correction_for_cropped_view(self):
        a=self.a
        self.assertTrue(a.reframe_wrist('sid'))
        self.assertFalse(a.reframe_wrist('sid'))
        a.move.assert_called_once()
        self.assertEqual(a.move.call_args.args[1:],(.044,'reframe'))
        self.assertEqual(a.current.call_count,2)
        np.testing.assert_allclose(a.planner.ik.call_args.args[0][:3,3],[.028,0,.001])
        self.assertIsNone(a.active[1])
        self.assertIsNone(a.planner.allowed)

    def test_no_wrist_ambiguity_or_unimproved_projection(self):
        a=self.a
        edge=a.views['d435'][0]
        for items in ([],[edge,edge],[a.focus],[dict(edge,top=[0,0,0])],
                      [dict(edge,span=[.028,.05])]):
            a.views['d435']=items
            self.assertFalse(a.reframe_wrist('sid'))
        a.views['d435']=[edge]
        a.projection=lambda v,tcp:np.array([[0.,0.]])
        self.assertFalse(a.reframe_wrist('sid'))
        a.move.assert_not_called()
        a.planner.ik.assert_not_called()

    def test_no_shift_with_stale_or_occupied_hand(self):
        a=self.a
        for obj,k,x in ((a,'active',None),(a,'locked',True),(a.planner,'allowed','held'),
                        (a.planner,'payload','held'),(a.d,'ctrl',np.zeros(16))):
            with patch.object(obj,k,x), self.assertRaisesRegex(ValueError,'invalid_reframe'):
                a.reframe_wrist('sid')
        a.current.side_effect=ValueError('stale_snapshot')
        with self.assertRaisesRegex(ValueError,'stale_snapshot'):
            a.reframe_wrist('sid')
        a.move.assert_not_called()

    def test_ik_and_original_sweep_cannot_be_bypassed(self):
        a=self.a
        a.planner.ik.return_value=None
        self.assertFalse(a.reframe_wrist('sid'))
        a.move.assert_not_called()
        a.reframing=None
        a.planner.ik.return_value=np.ones(7)
        a.move.side_effect=ValueError('planned collision')
        with self.assertRaisesRegex(ValueError,'planned collision'):
            a.reframe_wrist('sid')
        self.assertNotIn('end_s',a.reframing)
