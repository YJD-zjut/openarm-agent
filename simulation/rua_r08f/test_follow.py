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
        menus=[]
        s=NS(ops=[])
        for fixture in FIXTURES:
            a=local_actor('samples','receipts','seeded',fixture,workspace='coder')
            cfg,tools,task,budget=a.setup()
            methods=a.tools_for(s,a.methods)
            menus.append((cfg,tools,task,budget,a.system,methods))
            ok=dict(preview_id='p',track_target=False)
            a.validate_arguments(s,'execute_grasp_attempt',ok,methods)
            with self.assertRaises(NotStarted):
                a.validate_arguments(s,'execute_grasp_attempt',dict(ok,track_target='false'),methods)
        self.assertTrue(all(m==menus[0] for m in menus))
