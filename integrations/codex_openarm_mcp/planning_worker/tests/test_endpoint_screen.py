"""ROS message mocks, no ROS node or middleware startup."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from server import Checker, NAMES, SEGMENTS
from moveit_msgs.msg import PlanningScene
from moveit_msgs.srv import GetPositionIK


class EndpointScreenTests(unittest.TestCase):
    def checker(self, success):
        c=Checker.__new__(Checker)
        c._scene=PlanningScene()
        c.default_acm=deepcopy(c._scene.allowed_collision_matrix)
        c.scene=lambda:deepcopy(c._scene)
        def apply(scene):c._scene=deepcopy(scene)
        c.apply=apply
        self.requests=[]
        def call(kind,req):
            self.assertEqual(kind,'ik')
            self.assertEqual(req.ik_request.timeout.sec,2)
            self.assertFalse(req.ik_request.avoid_collisions)
            self.requests.append(req)
            response=GetPositionIK.Response();response.error_code.val=1 if success else -31
            response.solution=deepcopy(c._scene.robot_state)
            return response
        c.call=call
        c.validity=lambda state:{'valid':True,'contacts':[],'contact_details':[]}
        def no_plan(*args):raise AssertionError('Endpoint screen must not plan')
        c.plan=no_plan
        return c

    def payload(self):
        identity=[[1.,0.,0.,0.],[0.,1.,0.,0.],[0.,0.,1.,0.],[0.,0.,0.,1.]]
        return {'poses':{name:identity for name in ('pregrasp','grasp','lift')},
                'right_positions':[0.]*7,'object_pose_base':identity,
                'planning_scenario':'recorded_scene','replay_case_id':'target_identified',
                'observation_received_unix_ns':0}

    def test_endpoint_pass_is_not_full_path_pass_or_attachment(self):
        c=self.checker(True);result=c.check(self.payload(),endpoints_only=True)
        self.assertEqual(len(self.requests),3)
        self.assertTrue(result['all_endpoints_valid'])
        self.assertFalse(result['motion_plan_validated'])
        self.assertFalse(result['ready_for_execution'])
        self.assertEqual(set(result['segments']),set(SEGMENTS))
        self.assertTrue(all(r['status']=='not_requested' for r in result['segments'].values()))
        self.assertNotIn('current_target_red_cube', [a.object.id for a in c._scene.robot_state.attached_collision_objects])
        self.assertIn('right_d435_bracket_envelope', [a.object.id for a in c._scene.robot_state.attached_collision_objects])

    def test_endpoint_failure_preserves_actual_ik_code_and_original_budget(self):
        c=self.checker(False);result=c.check(self.payload(),endpoints_only=True)
        self.assertFalse(result['all_endpoints_valid'])
        self.assertEqual(result['goals']['grasp']['ik_error_code'],-31)
        self.assertFalse(result['motion_plan_validated'])

if __name__=='__main__':unittest.main()
