from unittest import TestCase
from unittest.mock import patch
from types import SimpleNamespace as NS
import numpy as np
from .carry_pixels import validate,raster
from .wrist_transfer import Transfer,depth_test
from .visibility_support import evidence,describe
from .landing_depth import LandingDepth,prior,raised
from .support_map import ORIGIN
from model import axes


def counts(n,m,near=0):
    return dict(pixels=n+m+near,nearer=near,matched=n,farther=m,outside=0,missing=0)


def pair(status='follows_tcp'):
    return dict(shift_mm=30.,moving=counts(100,0,900),
                fixed=counts(0,100) if status=='follows_tcp' else counts(100,0))


class Projection(TestCase):
    def test_alternatives_and_occlusion(self):
        self.assertEqual(describe(pair()),'follows_tcp')
        self.assertEqual(describe(pair('ambiguous')),'ambiguous')
        self.assertEqual(describe(dict(pair(),shift_mm=8.9)),'small_motion')
        self.assertEqual(describe(dict(pair(),fixed=counts(0,0,999))),'only_tcp_visible')
        self.assertEqual(evidence(counts(80,80)),'unresolved')
        self.assertEqual(evidence(counts(79,0)),'unresolved')
        self.assertEqual(evidence(counts(79,80)),'disagree')
        with self.assertRaises(ValueError):evidence(dict(counts(100,0),pixels=101))
        with self.assertRaises(ValueError):evidence(dict(counts(100,0),outside=True))

    def test_distinct_rays_and_missing_depth(self):
        pts=np.array([[0.,0.,1.],[0.,0.,1.3],[1.,0.,1.],[2.,0.,1.],[3.,0.,1.],[4.,0.,1.]])
        z=np.array([[1.,np.nan,.85,1.25]])
        img=np.zeros((1,4,3))
        (y,x),d,scale,lost=raster(pts,np.eye(4),np.eye(3),z.shape)
        self.assertEqual((len(y),len(x),lost),(4,4,1))
        np.testing.assert_allclose(d/scale,1.)
        a=depth_test(pts,(img,z,np.eye(4)),[1,2,3],intr=np.eye(3))
        for k in ('matched','missing','nearer','farther','outside'):self.assertEqual(a[k],1)
        self.assertEqual(a['pixels'],4)
        self.assertEqual(a['projected'],5)

    def test_fk_is_rigid(self):
        T=np.eye(4)
        T[:3,3]=[.2,-.1,.5]
        pts=np.array([[.2,-.2,.5]])
        a=Transfer(pts,[1,2,3],T,np.eye(4))
        np.testing.assert_allclose(a.anchored,[[0,-.1,0]])
        T[0,0]=-1
        with self.assertRaises(ValueError):validate(T)
        with self.assertRaises(ValueError):validate(np.full((4,4),np.nan))

    def test_only_nearer_valid_points_above_support(self):
        # One genuine return closer than the original, all others ambiguous.
        T=np.eye(4)
        T[:3,:3]=axes
        T[:3,3]=ORIGIN
        z=np.array([[.05,.05,.05,0.,np.nan,.1,.009,.05]])
        before=np.array([[.1,.05,np.inf,.1,.1,.2,.1,0.]])
        p=raised(z,before,np.eye(3),T,.075)
        self.assertEqual(len(p),1)
        np.testing.assert_allclose((p-ORIGIN)@axes,[[0.,0.,.05]],atol=1.e-14)

    def test_never_revive_a_released_anchor(self):
        p=dict(tool='place_on_support',status='completed',attempt_id='p',
               actual_after={'sim_time':2},stages=['carry','lower','release'])
        q=dict(tool='execute_grasp_attempt',status='completed',stages=['close','lift'],
               attempt_id='q',actual_before={'sim_time':0},actual_after={'sim_time':1})
        for stop in (p,dict(p,execution_unknown=True),dict(p,status='stopped'),
                     dict(p,stages=[],halted=True)):
            self.assertIsNone(prior([q,stop],[],2.))


class Persistence(TestCase):
    def setUp(self):
        self.frame=(None,np.ones((2,3)),np.eye(4))
        self.m=LandingDepth.__new__(LandingDepth)
        m=self.m
        m.sid='a'
        m.source={}
        m.last=0.
        m.last_key=None
        m.before=self.frame[1]
        m.camera=self.frame[2]
        m.bottom=np.array([ORIGIN+.1*axes[:,2]])
        self.measure=pair()
        m.move=NS(compare=lambda *x,**kw:self.measure)
        m.K=np.eye(3)
        m.seen=set()
        m.mask=np.ones((25,25),np.uint8)
        m.last_interior=np.zeros_like(m.mask)
        self.points=np.ones((5,3))
        self.cells=np.zeros_like(m.mask)
        self.cells[1:5,1:6]=1
        for name,cb in [('raised',lambda *a:self.points),('footprint',lambda p:self.cells)]:
            guard=patch('rua_r08f.landing_depth.'+name,cb)
            guard.start()
            self.addCleanup(guard.stop)

    def take(self,key,t):
        return self.m.observe(self.frame,key,t,np.eye(4))

    def test_two_exposures_and_current_counterevidence(self):
        self.assertFalse(self.take('b',1)['conflict'])
        self.measure=pair('ambiguous')
        self.assertFalse(self.take('c',2)['conflict'])
        self.measure=pair()
        r=self.take('d',3)
        self.assertTrue(r['conflict'])
        self.assertEqual((r['repeated_interior'],r['previous']),(6,'c'))
        with self.assertRaises(ValueError):self.take('b',4)
        with self.assertRaises(ValueError):self.take('a',5)
        with self.assertRaises(ValueError):self.take('g',3)

    def test_shifted_or_intermittent_pixels(self):
        self.take('b',1)
        self.cells=np.roll(self.cells,9,axis=1)
        self.assertFalse(self.take('c',2)['conflict'])
        self.points=np.zeros((0,3))
        self.assertFalse(self.take('d',3)['conflict'])
        self.points=np.ones((5,3))
        self.assertFalse(self.take('e',4)['conflict'])
        self.m.mask[:]=0
        self.assertFalse(self.take('f',5)['conflict'])
