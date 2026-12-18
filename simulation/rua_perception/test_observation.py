import unittest
import numpy as np
from rua_perception.observation import Identity,Observation
class Contracts(unittest.TestCase):
 def make(self,body=None,K=None):
  return Observation(Identity('s','b','camera',1.,'world','fixture'),np.zeros((8,10,3),np.uint8),np.ones((8,10)),np.array([[10,0,5],[0,10,4],[0,0,1.]]) if K is None else K,np.eye(4),body or dict(state_id='b',time_s=1.))
 def test_body_identity_and_time(self):
  for b in [dict(state_id='other',time_s=1.),dict(state_id='b',time_s=2.)]:
   with self.assertRaises(ValueError):self.make(body=b)
 def test_roi_intrinsics_and_history(self):
  o=self.make();r=o.region([2,1,8,6],'new')
  self.assertEqual(r['rgb'].shape,(5,6,3));self.assertEqual(r['K'][0,2],3);self.assertTrue(r['source']['historical']);self.assertFalse(r['new_information'])
  r['depth_m'][:]=0;self.assertTrue((o.view.depth==1).all())
 def test_invalid_region_and_calibration(self):
  o=self.make()
  for box in [[-1,0,5,5],[0,0,11,8],[1,1,1,5],[False,0,5,5]]:
   with self.assertRaises(ValueError):o.region(box)
  with self.assertRaises(ValueError):self.make(K=np.zeros((3,3)))
 def test_mask_requires_observed_support(self):
  o=self.make()
  for m in [np.ones((8,10),int),np.ones((2,2),bool),np.zeros((8,10),bool)]:
   with self.assertRaises(ValueError):o.geometry(m)
if __name__=='__main__':unittest.main()

class StateContracts(unittest.TestCase):
 def test_history_and_identity(self):
  from rua_perception.state import SelfWorld
  w=SelfWorld();s=dict(state_id='b',body_id='panda',frame='world',time_s=1.,tcp_m=[0,0,0],quat_xyzw=[0,0,0,1],velocity_m_s=None)
  w.record_body(s);w.record_body(s)
  with self.assertRaises(ValueError):w.record_body(dict(s,time_s=2.))
  self.assertIsNone(w.body('b')['prediction']);self.assertIsNone(w.body('b')['measurement']['velocity_m_s'])

class RegionLinkage(unittest.TestCase):
 def test_measurement_ids_do_not_claim_object_identity(self):
  o=Contracts().make();m=np.zeros((8,10),bool);m[1:7,1:9]=True
  def segment(box,current_state_id=None):return dict(source=o.provenance(),backend=dict(backend='controlled test mask'),instances=[dict(mask=m.copy(),features=dict(pixels=int(m.sum())))])
  o.segment_region=segment
  a=o.region_evidence([0,0,10,8]);b=o.region_evidence([0,0,10,8]);r=a['regions'][0]
  self.assertEqual(r['region_id'],b['regions'][0]['region_id']);self.assertIsNone(r['semantic_object_id']);self.assertEqual(r['coordinate_frame'],'world')
  m[1,1]=False;c=o.region_evidence([0,0,10,8]);self.assertNotEqual(r['region_id'],c['regions'][0]['region_id'])

class FrameSemantics(unittest.TestCase):
 def test_conditional_axes_and_unknown(self):
  from rua_perception.state import SelfWorld
  w=SelfWorld()
  for key,quat in [('before',[0,0,0,1]),('after',[1,0,0,0]),('unknown',None)]:
   w.record_body(dict(body_id='openarm',state_id=key,time_s=1.,frame='base',quat_xyzw=quat))
  for key,frame,z in [('before','tcp',1),('after','tcp',-1),('after','base',1)]:
   r=w.project_translation(key,frame,[0,0,1])
   self.assertEqual(r['conditional_translation_m'][2],z)
   self.assertFalse(r['executed']);self.assertIsNone(r['feasible'])
  for key,frame in [('unknown','tcp'),('before','world')]:
   with self.assertRaises(ValueError):w.project_translation(key,frame,[0,0,1])
