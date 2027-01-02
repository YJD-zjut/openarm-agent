from hashlib import sha256
from types import SimpleNamespace as NS
from unittest import TestCase
from unittest.mock import patch
import numpy as np
from model import axes,K
from rua_r08m.foundation.controls import check_sensor
from .carried_height import readback,present,current,attach
from .support_map import ORIGIN


class Height(TestCase):
    def setUp(self):
        a=np.eye(4)
        a[:3,:3]=axes@np.diag([1.,-1.,-1.])
        a[:3,3]=ORIGIN+.03*axes[:,2]
        t=a.copy()
        t[:3,3]+=.09*axes[:,0]+.08*axes[:,2]
        cam=a.copy()
        cam[:3,3]=ORIGIN+.6*axes[:,2]
        y,x=np.mgrid[-8:9,-8:9].reshape(2,-1)
        points=ORIGIN+np.c_[.002*x,.002*y,np.full(len(x),.05)]@axes.T
        item=dict(edge=False,height=.05,pixels=len(x),rgb=[1,2,3])
        obs=dict(snapshot='old',attempt='grasp',at=.3,xyz_sha256=sha256(points.tobytes()).hexdigest())
        self.region=(obs,points,item)
        op=dict(operation_number=1,attempt_id='grasp',actual_before=dict(sim_time=0.),
                actual_after=dict(sim_time=2.),alignment=dict(snapshot_id='old',estimate=dict(d435=item)))
        self.src=op,dict(actual_tcp=a,initial_time=.4,plane_reference=dict(at_s=1.,slide_m=.015))
        self.r=dict(snapshot_id='new',operation_number=1,slide_m=.014,
                    clock=dict(sample_s=3.),tcp_pose=dict(T_base_tcp=t),body_measurement=dict(sim_time=3.))
        self.z=np.zeros((K['d415']['height'],K['d415']['width']))
        self.frame=(np.zeros((*self.z.shape,3),np.uint8),self.z,cam)

    def show(self):
        v=present(readback(self.r,self.frame,self.src,self.region))
        check_sensor(v)
        self.assertEqual(v['slider_change_mm'],-1.)
        return v

    def test_visible_transfer_and_local_table(self):
        self.z[:]=.60
        self.z[:,int(K['d415']['ppx'])+45:]=.47
        r=self.show()
        self.assertEqual(r['measured_top_depth_fit'],'follows_tcp')
        self.assertEqual(r['if_no_slip_bottom_above_desk_mm'],[80.,80.])
        self.assertAlmostEqual(r['nearby_d415_level']['above_desk_mm'],0.,places=1)

    def test_rise_is_not_sufficient(self):
        for z,fit in ((0.,'unknown'),(np.nan,'unknown'),(.39,'unknown'),(.55,'at_anchor'),(.6,'neither')):
            with self.subTest(z=z):
                self.z[:]=z
                r=self.show()
                self.assertEqual(r['measured_top_depth_fit'],fit)
                self.assertFalse(any('bottom' in k for k in r))
                if not (z>0):self.assertIsNone(r['nearby_d415_level'])

    def test_wrong_wrist_changed_depth_and_bad_measurement(self):
        for k,v in [('attempt','other'),('at',.5),('snapshot','other'),('xyz_sha256','')]:
            with self.assertRaises(ValueError):
                readback(self.r,self.frame,self.src,(dict(self.region[0],**{k:v}),*self.region[1:]))
        for value in (dict(self.r,operation_number=0),dict(self.r,slide_m=np.nan),
                      dict(self.r,body_measurement=dict(sim_time=3.1))):
            with self.assertRaises(ValueError):readback(value,self.frame,self.src,self.region)
        self.frame[2][0,:3]*=-1
        with self.assertRaises(ValueError):self.show()

    def test_no_stale_or_unavailable_read(self):
        self.assertIsNone(present(readback(self.r,self.frame,None,self.region)))
        self.assertIsNone(present(readback(self.r,self.frame,self.src,None)))
        with self.assertRaisesRegex(ValueError,'unbound snapshot'):
            current(NS(snap='other'),self.r)

    def test_optional_and_immutable(self):
        v=dict(snapshot_id='s')
        d=NS(time=3.,ctrl=np.zeros(1),qpos=np.zeros(1),qvel=np.zeros(1))
        events=[]
        runtime=NS(owner=NS(isolated=False,busy=False),terminal=None,receipts={'r':v},
                   sim=NS(snap='s',ops=[],locked=False,d=d),emit=lambda name,**k:events.append(k))
        with patch('rua_r08f.carried_height.current',side_effect=ValueError):
            self.assertIs(attach(runtime,'r',v),v)
            self.assertEqual(events[0]['error'],'ValueError')
        def bad(*args):d.time+=1.
        with patch('rua_r08f.carried_height.current',side_effect=bad):
            with self.assertRaisesRegex(RuntimeError,'changed the body'):attach(runtime,'r',v)
