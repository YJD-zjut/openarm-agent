"""Independent sensor-only test; no top detection, dispatch, FK or policy."""
import json
from types import SimpleNamespace as NS
from unittest import TestCase
from jsonschema import validate
import numpy as np
from PIL import Image
from model import WS,read
from rua_perception.observation import Observation,Identity
from rua_g.queries import RegionQueries


class TestRegion(TestCase):
    def setUp(self):
        self.e=RegionQueries('E05','place')
        self.tool=self.e.setup()[1][-1]['function']
        self.s=NS(snap='now',cameras_by_id={})

    def register(self,sid,cam,t,rgb,z,K,T):
        self.s.cameras_by_id[sid,cam]=Observation(
            Identity(sid,sid,cam,t,'base','isolated OpenArm'),rgb,z,K,T,dict(state_id=sid,time_s=t))

    def query(self,sid,cam,box,direction):
        a=dict(snapshot_id=sid,camera=cam,box=box,direction_base=direction)
        validate(a,self.tool['parameters'])
        result=self.e.call(self.s,self.tool['name'],a,{})
        json.dumps(result,allow_nan=False)
        self.assertFalse(result['execution_authorized'])
        self.assertIsNone(result['full_width_m'])
        return result

    def test_edge_sloped_invalid_and_identity(self):
        self.register('now','d415',1.,np.zeros((2,2,3)),np.array([[1.,1.02],[0.,0.]]),np.eye(3),np.eye(4))
        q=lambda box,axis:self.query('now','d415',box,axis)
        x=q([0,0,2,2],[0,0,-2])
        self.assertEqual(x['valid'],2)
        self.assertEqual(x['interval_m'],[-1.02,-1.])
        self.assertFalse(x['source']['historical'])
        self.assertIsNone(q([0,1,2,2],[1,0,0])['visible_span_m'])
        for box,axis in [([1,0,3,2],[1,0,0]),([0,0,1,2],[0,0,0])]:
            with self.assertRaises(ValueError):q(box,axis)
        self.s.cameras_by_id['now','d435']=self.s.cameras_by_id['now','d415']
        with self.assertRaisesRegex(ValueError,'observation_identity'):
            self.query('now','d435',[0,0,2,2],[1,0,0])

    def test_real_archive(self):
        root=WS/'FM-01'
        p=root/'runs'/read(root/'ledger.json')['A07']['folder']
        sid='1256a3e134ae47b797e5c31179b5479e'
        for cam,f in read(p/(sid+'.json'))['frames'].items():
            c=f['components']
            k=c['intrinsics']
            K=np.array([[k['fx'],0,k['ppx']-.5],[0,k['fy'],k['ppy']-.5],[0,0,1.]])
            T=np.array(f['T_base_optical'])
            z=np.load(p/c['depth_m'])
            self.register(sid,cam,f['sim_time'],np.asarray(Image.open(p/c['image'])),z,K,T)
            x,y=k['width']//2,k['height']//2
            # Fixed central ROI. No use of privileged identities or evaluation data.
            box=[x-10,y-10,x+10,y+10]
            r=self.query(sid,cam,box,[1,2,-2])
            self.assertTrue(r['source']['historical'])
            values=[]
            for v in range(y-10,y+10):
                for u in range(x-10,x+10):
                    depth=float(z[v,u])
                    if np.isfinite(depth) and depth>0:
                        xyz=T@[(u+.5-k['ppx'])*depth/k['fx'],(v+.5-k['ppy'])*depth/k['fy'],depth,1]
                        values.append((xyz[0]+2*xyz[1]-2*xyz[2])/3)
            self.assertEqual(r['valid'],len(values))
            np.testing.assert_allclose(r['interval_m'],[min(values),max(values)],rtol=0,atol=1e-12)
            print(sid,cam,box,r['valid'],r['interval_m'])
