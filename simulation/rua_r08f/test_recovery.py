"""No solver, environments, episode directories, inference or network."""
from types import SimpleNamespace as NS
from unittest import TestCase
import numpy as np
from model import axes,table
from .occlusion import hypotheses,complete,rays
from .recovery import unique_match,WristRecovery


class RangeEvidence(TestCase):
    def setUp(self):
        top=table+axes[:,2]*.22
        self.prior=dict(top=top.tolist(),height=.055,span=[.078,.049],rgb=[60]*3,edge=False,yaw=0.)
        self.short=dict(self.prior,span=[.053,.049])
        self.T=np.eye(4)
        self.T[:3,:3]=axes@np.diag([1.,-1.,-1.])
        self.T[:3,3]=top+axes[:,2]
        self.z=np.full((480,640),1.12)
        self.rgb=np.zeros((*self.z.shape,3))
        self.std=np.full(3,14.)
        self.pixels=[]
        for axis,s,amount in [(0,1,.025),(1,-1,.029)]:
            indices,target,scale=rays(self.short,axis,s,amount,self.T,self.z.shape)
            np.testing.assert_allclose(target,1.)
            self.assertGreater(len(target),0)
            self.assertTrue(np.all(scale>=1))
            self.pixels.append(indices)
        self.z[self.pixels[0]]=.91

    def infer(self,*patches):
        return complete(self.prior,self.std,(self.rgb,self.z,self.T),patches or [self.short],0)[0]

    def test_closer_rays_and_full_dimensions(self):
        p=self.infer()
        np.testing.assert_allclose(p['span'],self.prior['span'])
        np.testing.assert_allclose(p['top'],self.short['top']+.0125*axes[:,0])
        self.assertIsNone(self.infer(self.prior))
        self.assertIsNone(self.infer(self.short,self.short))
        self.assertIsNone(self.infer(self.short,self.prior))
        for kw in [dict(rgb=[90]*3),dict(edge=True),dict(height=.089)]:
            self.assertIsNone(self.infer(dict(self.short,**kw)))

    def test_reject_missing_nonfinite_and_exposed_ray(self):
        y,x=[p[0] for p in self.pixels[0]]
        for d in [0.,1.12,np.nan,np.inf]:
            self.z[y,x]=d
            self.assertIsNone(self.infer())
        self.z[self.pixels[0]]=1.
        self.assertIsNone(self.infer())

    def test_require_independent_disambiguation(self):
        self.z[self.pixels[1]]=.78
        self.assertIsNone(self.infer())
        pts,_=hypotheses(self.prior,self.std,(self.rgb,self.z,self.T),[self.short],0)
        self.assertEqual(len(pts),2)
        a,b=pts
        self.assertEqual(unique_match(pts,[b]),(1,0))
        self.assertIsNone(unique_match(pts,[a,b]))
        self.assertIsNone(unique_match(pts,[a,a]))
        self.assertIsNone(unique_match([a,a],[a]))
        for w in [dict(b,edge=True),dict(b,height=.09),self.short]:
            self.assertIsNone(unique_match(pts,[w]))


class Gate(TestCase):
    def setUp(self):
        class Spy:
            def dispatch(self,*a,**k):
                return self.reviewing
        class Trial(WristRecovery,Spy):
            pass
        s=self.s=Trial()
        s.locked=False
        s.d=NS(qpos=np.full(18,.044),ctrl=np.full(16,.044))
        s.m=NS(actuator_ctrlrange=np.full((16,2),.044))
        s.planner=NS(payload=None,allowed=None)
        s.review=dict(snapshot='fresh',plans={'pick':dict(stopped='one')})
        s.snap='fresh'
        s.ops=[dict(attempt_id='one')]
        s.previews={'pick':('fresh','d415',0)}

    def test_stale_empty_and_explicit_opt_out(self):
        s=self.s
        act=lambda **kw:s.dispatch('execute_grasp_attempt',preview_id='pick',**kw)
        self.assertEqual(act(),dict(stopped='one'))
        self.assertIsNone(s.reviewing)
        self.assertIsNone(act(track_target=False))
        s.planner.payload=True
        self.assertIsNone(act())
        s.planner.payload=None
        s.ops.append(dict(attempt_id='two'))
        self.assertIsNone(act())
        s.ops.pop()
        s.snap='later'
        self.assertIsNone(act())
        self.assertIsNone(s.review)

    def test_no_correction_without_current_independent_owner(self):
        s=self.s
        s.current=lambda sid:None
        s.focus=dict(top=[.2,.3,.4])
        s.reviewing=dict(pair=[0,0],wrist='new',options=[s.focus])
        s.views=dict(d435=[s.focus])
        s.active=('fingers',None)
        with self.assertRaisesRegex(ValueError,'stale_wrist_review'):
            s.inspected_reference(None,s.focus,None,'new')
