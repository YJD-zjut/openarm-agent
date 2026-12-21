from unittest import TestCase
import numpy as np
from scipy.spatial.transform import Rotation
from rua_perception.state import SelfWorld
from rua_perception.observation import Identity,Observation
from rua_r04.stream import Stream


class PoseEvidence(TestCase):
    def setUp(self):
        self.memory=SelfWorld()

    def obs(self,t,visible=True,angle=0.,camera='chest',tcp=True):
        sid=f'{t}-{camera}'
        rgb=np.zeros((32,40,3),np.uint8)
        if visible:rgb[8:20,8:16]=[250,204,12]
        rot=Rotation.from_euler('z',angle)
        body=dict(state_id=sid,body_id='test',frame='base',time_s=t,tcp_m=[0.,0.,0.])
        body['quat_xyzw' if tcp else 'tool_body_quat_xyzw']=rot.as_quat().tolist()
        self.memory.record_body(body)
        transform=np.eye(4)
        transform[:3,:3]=rot.as_matrix()
        obs=Observation(Identity(sid,sid,camera,t,'base','synthetic'),rgb,np.ones((32,40)),
                        np.diag([100.,100.,1.]),transform,body)
        self.memory.attach(obs)
        return obs

    def seed(self):
        initial=self.obs(1.)
        stream=Stream(self.memory,'ref',initial,[10,10],run='test')
        self.add(stream,initial,1)
        return stream

    def add(self,s,obs,t,closed=True):
        return s.ingest(obs,t,dict(left=closed,right=closed),replay=True)

    def test_rigid_prediction(self):
        s=self.seed()
        r=self.add(s,self.obs(2.,angle=np.pi/2),2)
        self.assertEqual(r['inference'],'conditional')
        self.assertLess(r['tcp_rigid_error_m'],1e-12)
        self.assertGreater(r['translating_error_m'],.1)
        self.assertIsNone(r['load'])
        r=self.add(s,self.obs(3.,angle=np.pi/2),3,False)
        self.assertEqual(r['inference'],'contact_evidence_lost')
        self.assertNotIn('tcp_rigid_error_m',r)

    def test_tool_body_is_not_tcp(self):
        initial=self.obs(1.,tcp=False)
        s=Stream(self.memory,'ref',initial,[10,10],run='test')
        self.add(s,initial,1)
        r=self.add(s,self.obs(2.,angle=.3,tcp=False),2)
        self.assertNotIn('tcp_rigid_prediction_m',r)
        self.assertEqual(r['orientation_source'],'tool_body_or_missing')

    def test_first_visibility_and_reappearance(self):
        s=self.seed()
        self.add(s,self.obs(2.,False,camera='wrist'),2)
        first=self.add(s,self.obs(3.,camera='wrist'),3)
        self.assertEqual(first['identity'],'first_candidate')
        self.add(s,self.obs(4.,False,camera='wrist'),4)
        again=self.add(s,self.obs(5.,camera='wrist'),5)
        self.assertEqual(again['identity'],'reappeared_unconfirmed')
        self.assertEqual(again['last_candidate_revision'],first['revision'])

    def test_receipt_revokes_prediction(self):
        s=self.seed()
        s.receipt('ended','unknown',1.)
        r=self.add(s,self.obs(2.,angle=.3),2)
        self.assertIsNone(r['prediction_m'])
        self.assertIsNone(r['delta_m'])
        self.assertEqual(r['identity'],'reacquire_after_execution')
