from types import SimpleNamespace as NS
from unittest import TestCase
from unittest.mock import patch
import numpy as np
from .landing_view import LandingView
from .target_track import ASSOCIATION_M
from .idle_clock import IdleClock,SURFACE_STOP


class TestLanding(TestCase):
    def setUp(self):
        self.T=np.eye(4)
        self.z=np.ones((3,4))
        self.frame=(None,self.z,self.T)
        self.seed=dict(top=[0.,0.,.4],height=.05,span=[.06,.04],edge=False,rgb=[12.,30.,80.])
        self.entered=dict(self.seed,top=[.2,0.,.4])
        self.surfaces=[self.entered]
        self.tr=NS(index=1,anchor=NS(color_std=np.full(3,14)),observe=lambda *args:dict(status='occluded'))
        self.members=np.nonzero(self.z)
        self.x=LandingView.__new__(LandingView)
        self.x.source='snap'
        self.x.inv=self.T.copy()
        self.x.point=[.2,0.]
        self.x.last=1.
        self.x.camera=self.T.copy()
        self.x.anchors=[(self.seed,self.tr,self.members,np.full(12,.9))]
        self.x.level=True
        self.covers=True
        def seen(*args,members):
            members.extend(self.members for p in self.surfaces)
            return self.surfaces
        for method,f in (
            ('patches',seen),('polygon',lambda p:p),('distance_mm',lambda xy,v:[-10.]),
            ('at_point',lambda *args:self.covers)):
            context=patch('rua_r08f.landing_view.'+method,f)
            context.start()
            self.addCleanup(context.stop)

    def changed(self,t=2.):
        return self.x.observe(self.frame,'key',t,self.T)['status']=='new_surface_at_point'

    def test_confirmed_entry(self):
        self.assertTrue(self.changed())
        with self.assertRaises(ValueError):self.changed()

    def test_own_object(self):
        self.T[0,3]=.2
        self.x.camera=self.T.copy()
        self.assertFalse(self.changed())

    def test_ambiguity_and_no_exposure(self):
        self.surfaces.append(dict(self.entered))
        self.assertFalse(self.changed())
        self.surfaces.pop()
        self.covers=False
        self.assertFalse(self.changed(3.))
        self.covers=True
        self.x.anchors=[]
        self.assertFalse(self.changed(4.))

    def test_invalid_or_occluded_original_rays(self):
        self.z.ravel()[:6]=np.nan
        self.assertFalse(self.changed())
        self.z.ravel()[:6]=.7
        self.assertFalse(self.changed(3.))
        self.z.ravel()[:6]=.9+.5*ASSOCIATION_M
        self.assertFalse(self.changed(4.))

    def test_changed_calibration(self):
        self.T[1,3]+=.01
        with self.assertRaises(ValueError):self.changed()

    def test_unmatched_surface(self):
        self.entered['rgb']=[240.,230.,42.]
        self.assertFalse(self.changed())

    def test_clock_after_seen_surface(self):
        cell=NS(actor=NS(writes={'place_on_support'}),owner=NS(isolated=False),
            sim=NS(locked=False,snap=None,d=NS(time=5.1)),terminal=None,emit=lambda *a,**kw:None)
        c=IdleClock(cell,now=lambda:1)
        c.after(3,'place_on_support',dict(id='cid',value=dict(attempt_id='a',status='stopped',
                                           reason=SURFACE_STOP,stages=['carry'])))
        self.assertTrue(c.possible and c.active)
