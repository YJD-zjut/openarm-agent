import unittest
from openarm_agent.local_geometry import assess_grasp_evidence
class GraspDepthEvidence(unittest.TestCase):
 def test_no_full_lift_from_top_rise(self):
  r=assess_grasp_evidence(contact_candidate=True,robot_lift_mm=34,visible_surface_rise_mm=29,rise_uncertainty_mm=3,depth_valid=True,visual_lift=False)
  self.assertEqual(r['state'],'lift_candidate');self.assertTrue(r['conflicting_visual_depth'])
 def test_invalid_depth_cannot_override_visual(self):
  r=assess_grasp_evidence(contact_candidate=True,robot_lift_mm=34,visible_surface_rise_mm=29,rise_uncertainty_mm=3,depth_valid=False,visual_lift=False)
  self.assertEqual(r['state'],'uncertain')
 def test_missing_uncertainty_not_invented(self):
  r=assess_grasp_evidence(contact_candidate=True,robot_lift_mm=34,visible_surface_rise_mm=29,depth_valid=True)
  self.assertFalse(r['depth_supports_visible_surface_rise'])
 def test_sustained_full_clearance_confirms(self):
  r=assess_grasp_evidence(contact_candidate=True,robot_lift_mm=34,visible_surface_rise_mm=29,rise_uncertainty_mm=3,depth_valid=True,full_object_clearance=True,sustained_hold=True)
  self.assertEqual(r['state'],'grasp_confirmed')
 def test_noise_does_not_confirm(self):
  r=assess_grasp_evidence(contact_candidate=True,robot_lift_mm=34,visible_surface_rise_mm=1,rise_uncertainty_mm=3,depth_valid=True)
  self.assertFalse(r['depth_supports_visible_surface_rise'])
if __name__=='__main__':unittest.main()
