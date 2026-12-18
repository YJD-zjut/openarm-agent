import unittest
import numpy as np
from rua_perception.observation import Identity,Observation
class Contracts(unittest.TestCase):
 def make(self,body=None,K=None):
  return Observation(Identity('s','b','camera',1.,'world','fixture'),np.zeros((8,10,3),np.uint8),np.ones((8,10)),np.array([[10,0,5],[0,10,4],[0,0,1.]]) if K is None else K,np.eye(4),body or dict(state_id='b',time_s=1.))
 def test_region_pairing(self):
  from rua_perception.state import SelfWorld
  w=SelfWorld()
  for sid,t in [('b',1.),('later',2.)]:
   w.record_body(dict(body_id='arm',state_id=sid,time_s=t,frame='world'))
  w.attach(self.make())
  mask=np.ones((8,10),bool)
  r=w.record_region('a','s','camera',mask)
  self.assertEqual(r['valid'],80)
  self.assertEqual(r['measurement']['position_m'][2],1.)
  with self.assertRaises(ValueError):w.record_region('a','s','camera',~mask)
  with self.assertRaises(ValueError):w.record_region('a','s','camera',mask.astype(int))
  with self.assertRaisesRegex(ValueError,'conflicting_snapshot_state'):
   w.attach(Observation(Identity('s','later','second',2.,'world','fixture'),
    np.zeros((8,10,3),np.uint8),np.ones((8,10)),np.eye(3),np.eye(4),dict(state_id='later',time_s=2.)))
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

 def test_object_measurement_pairing_and_unknowns(self):
  from rua_perception.state import SelfWorld,ObjectMeasurement
  w=SelfWorld();s=dict(state_id='b',body_id='panda',frame='world',time_s=1.,tcp_m=[0,0,0],quat_xyzw=[0,0,0,1],velocity_m_s=None)
  w.record_body(s)
  w.record_body(dict(s,state_id='b2',time_s=2.))
  a=ObjectMeasurement('a','snap','b',1.,'world',(0,0,0.1),(0.1,0.1,0.1),True,.8,'depth',0)
  a2=ObjectMeasurement('a','next','b2',2.,'world',(0.2,0,0.1),None,True,.7,'depth',1)
  b=ObjectMeasurement('b','snap','b',1.,'world',(0.1,0,0.1),None,True,None,'depth',0)
  b2=ObjectMeasurement('b','next','b2',2.,'world',(0.3,0,0.1),None,True,None,'depth',1)
  from dataclasses import replace
  w.record_object(a2);w.record_object(a);w.record_object(b);w.record_object(b2)
  w.record_object(replace(a,revision=1))
  self.assertEqual([v['time_s'] for v in w.object_history('a')],[1.,1.,2.])
  with self.assertRaisesRegex(ValueError,'conflicting_snapshot_state'):
   w.record_object(replace(a2,snapshot_id='snap',revision=2))
  w.record_object(replace(b2,revision=2,visible=False))
  with self.assertRaisesRegex(ValueError,'unobserved_object'):w.measured_relation('a','b','next')
  self.assertEqual(w.object('a','snap')['unknown'][0],'full_shape')
  self.assertEqual(w.object('a','snap')['revision'],1)
  self.assertEqual([x['revision'] for x in w.object_history('a','snap')],[0,1])
  rel=w.measured_relation('a','b','snap')
  self.assertAlmostEqual(rel['distance_m'],.1)
  self.assertIsNone(rel['semantic_relation'])
  with self.assertRaises(ValueError):w.record_object(ObjectMeasurement('a','other','b',2.,'world',(0,0,0.1),None,True,None,'depth'))
  with self.assertRaises(ValueError):w.record_object(ObjectMeasurement('c','snap','other',1.,'world',(0,0,0.1),None,True,None,'depth'))
  with self.assertRaises(ValueError):w.record_object(ObjectMeasurement('c','snap2','b',1.,'camera',(0,0,0.1),None,True,None,'depth'))
  with self.assertRaises(ValueError):w.record_object(ObjectMeasurement('a','snap','b',1.,'world',(0.5,0,0.1),None,True,None,'depth',0))
  with self.assertRaises(ValueError):ObjectMeasurement('bad','s','b',1.,'world',(0,0,0.1),None,1,None,'depth')
  with self.assertRaises(ValueError):w.measured_relation('a','b','missing')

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

class CameraEvidence(unittest.TestCase):
 def test_projection_depth_and_time(self):
  a,b=Contracts().make(),Contracts().make()
  p=a.view.xyz[2,3].tolist()
  rows=b.project_evidence(a,[p,[0,0,-1],[100,100,1]])['points']
  np.testing.assert_allclose(rows[0]['uv_px'],[3,2])
  self.assertEqual(rows[0]['depth_minus_expected_m'],0)
  self.assertFalse(rows[1]['in_frame']);self.assertFalse(rows[2]['in_frame'])
  z=Observation(a.identity,a.rgb,np.zeros_like(a.view.depth),a.K,np.eye(4),a.body)
  self.assertIsNone(z.project_evidence(a,[p])['points'][0]['depth_m'])
  b.identity=Identity('other','new','wrist',2.,'world','fixture')
  with self.assertRaises(ValueError):b.project_evidence(a,[p])
