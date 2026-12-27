import json, unittest
import numpy as np
from types import SimpleNamespace as NS
from rua_r07c.region import RegionRead
from rua_r07b.spatial import SpatialRead
from rua_r07b.test_spatial import hand,Echo,setup,Candidate


class TestRegion(unittest.TestCase):
    def setUp(self):
        s=self.s=type('Session',(RegionRead,SpatialRead,Echo),{})()
        s.snapshot=dict(snapshot_id='a',state_id='s')
        s.current=lambda:dict(id='s',time=1)
        s.log=NS(inflight=False)
        s.unknown=False
        rgb=np.zeros((14,14,3),np.uint8)
        rgb[1:7,1:7,0]=rgb[9:,9:,0]=255
        z=np.ones((14,14))
        z[1,:]=2
        s.arm=NS(data=dict(hand=json.dumps(hand()),cam=rgb,cam_z=z,cam_K=np.eye(3),cam_T=np.eye(4)))
        self.r=dict(status='read',query=dict(snapshot_id='a',camera='cam',x=3,y=3),
                    world_m=[3,3,1],state_id='s',measured_sim_s=1)
    def get(self):
        return self.s.feedback('c',self.r)['visible_region']
    def test_extent(self):
        a=self.get()
        self.assertEqual((a['pixels'],a['inner_pixels']),(36,16))
        self.assertEqual(a['world_xyz_max_m'][2],2)
        self.assertEqual(a['inner_world_min_max_m'][1][2],1)
        self.assertEqual(a['along_jaw_from_TCP_m'],[2,6])
        self.assertNotIn('visible_region',self.r)
    def test_merge(self):
        self.s.arm.data['cam'][6:10,6:10,0]=255
        self.assertTrue(self.get()['clipped_by_frame'])
    def test_unknown(self):
        self.r['world_m'][2]=0
        self.assertIn('unknown',self.get())
        self.s.arm.data['cam'][:]=127
        self.assertIn('unknown',self.get())
    def test_stale(self):
        for k in ('inflight','unknown'):
            obj=self.s if k=='unknown' else self.s.log
            setattr(obj,k,True)
            self.assertIs(self.r,self.s.feedback('c',self.r))
            setattr(obj,k,False)
        self.r['query']['snapshot_id']='old'
        self.assertIs(self.r,self.s.feedback('c',self.r))
    def test_schema(self):
        x=setup(type('Session',(RegionRead,SpatialRead,Candidate),{})).model_tools
        y=setup(type('Session',(SpatialRead,Candidate),{})).model_tools
        self.assertIn('visible connected',str(x))
        for t in x+y:t['function'].pop('description',None)
        self.assertEqual(x,y)
