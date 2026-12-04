import unittest
from openarm_agent.schemas import Skill
from openarm_agent.skill_graph import grasp_cycle_choices

class GraspCycleAdmission(unittest.TestCase):
    def test_missing_geometry_prevents_approach(self):
        self.assertNotIn(Skill.APPROACH,grasp_cycle_choices('prepared',{'path_reviewed':True}))
    def test_fk_arrival_alone_does_not_authorize_close(self):
        self.assertNotIn(Skill.GRASP,grasp_cycle_choices('aligned',{'actual_state_fresh':True,'fk_arrived':True}))
    def test_grasp_contact_alone_does_not_authorize_lift(self):
        self.assertNotIn(Skill.LIFT,grasp_cycle_choices('closed',{'grasp_candidate':True}))
    def test_missing_local_view_requires_observation(self):
        self.assertNotIn(Skill.PREPARE_GRASP,grasp_cycle_choices('local',{'local_target_visible':False}))
    def test_complete_phase_evidence_exposes_skills(self):
        cases=[('global',{'global_target_visible':True},Skill.MOVE_TO_OBSERVATION_POSE),('local',{'local_target_visible':True},Skill.PREPARE_GRASP),('prepared',{'current_geometry_ready':True,'path_reviewed':True},Skill.APPROACH),('approached',{'actual_state_fresh':True,'correction_target_reviewed':True},Skill.VISUAL_ALIGN),('aligned',{'actual_state_fresh':True,'physical_jaw_placement_supported':True},Skill.GRASP),('closed',{'grasp_candidate':True,'lift_path_reviewed':True},Skill.LIFT),('lifted',{},Skill.VERIFY)]
        for phase,evidence,skill in cases:self.assertIn(skill,grasp_cycle_choices(phase,evidence))
    def test_failure_reopens_observation(self):
        self.assertIn(Skill.OBSERVE_LOCAL,grasp_cycle_choices('verified',{'grasp_confirmed':False}))
    def test_confirmed_completion_stops(self):
        self.assertEqual(grasp_cycle_choices('verified',{'grasp_confirmed':True}),(Skill.STOP,))
if __name__=='__main__':unittest.main()
