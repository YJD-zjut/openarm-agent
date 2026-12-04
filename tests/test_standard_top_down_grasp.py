import copy
from pathlib import Path
import sys
import unittest

import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from planning.standard_top_down_grasp import generate_template, from_actual_observation


class StandardGraspTests(unittest.TestCase):
    def setUp(self):
        self.cfg={'base_frame':'openarm_body_link0','tcp_link':'openarm_right_hand_tcp',
            'table_z_m':.10,'block_center_xy_m':[.20,-.15],
            'table_bounds_xy_m':[[-.6,.6],[-.6,.6]],'table_thickness_m':.02,
            'block_size_m':.05,'tcp_to_contact_center_m':[.01,.02,.005],
            'contact_center_measurement_note':'synthetic fixture only',
            'approach_axis_tcp':[0,0,1],'closing_axis_tcp':[0,1,0],
            'closing_axis_base_yaw_deg':0,'tool_bounds_tcp_m':[[-.05,.05],[-.06,.06],[-.1,.015]],
            'workspace_bounds_base_m':[[-.8,.8],[-.8,.8],[-.1,.8]],
            'observation_contact_height_above_table_m':.20,
            'pregrasp_contact_height_above_table_m':.10,
            'lift_contact_height_above_table_m':.15,
            'descent_waypoint_spacing_m':.005,'minimum_table_clearance_m':.005}

    def test_actual_contact_offset_not_tcp_equals_block(self):
        t=generate_template(self.cfg);T=np.array(t['key_poses']['grasp']['tcp_matrix'])
        contact=T[:3,3]+T[:3,:3]@np.array(self.cfg['tcp_to_contact_center_m'])
        np.testing.assert_allclose(contact,[.2,-.15,.125])
        self.assertFalse(np.allclose(T[:3,3],contact))

    def test_all_waypoints_fixed_downward_orientation_and_small_steps(self):
        t=generate_template(self.cfg);R=np.array(t['key_poses']['grasp']['tcp_matrix'])[:3,:3]
        np.testing.assert_allclose(R@[0,0,1],[0,0,-1],atol=1e-10)
        self.assertAlmostEqual(np.linalg.det(R),1)
        for segment in t['segments'].values():
            matrices=np.array([p['tcp_matrix'] for p in segment])
            self.assertTrue(np.allclose(matrices[:,:3,:3],R))
            self.assertLessEqual(np.max(np.abs(np.diff(matrices[:,2,3]))),.005+1e-9)

    def test_missing_contact_offset_blocks_generation(self):
        self.cfg['tcp_to_contact_center_m']=None
        with self.assertRaisesRegex(ValueError,'Missing measured'):
            generate_template(self.cfg)

    def test_square_cube_contact_planes(self):
        for yaw, normal in [(0,[1,0,0]),(90,[0,1,0]),(180,[-1,0,0])]:
            self.cfg['closing_axis_base_yaw_deg']=yaw
            t=generate_template(self.cfg)
            for pose in t['key_poses'].values():
                R=np.array(pose['tcp_matrix'])[:3,:3]
                np.testing.assert_allclose(R@[0,1,0],normal,atol=1e-10)
                np.testing.assert_allclose(R@[0,0,1],[0,0,-1],atol=1e-10)

    def test_full_tool_collision_blocks_even_with_tcp_above_table(self):
        self.cfg['tool_bounds_tcp_m'][2][1]=.08
        with self.assertRaisesRegex(ValueError,'clearance'):
            generate_template(self.cfg)

    def test_nonfinite_height_and_workspace_rejected(self):
        for value in (float('nan'),float('inf')):
            cfg=copy.deepcopy(self.cfg);cfg['table_z_m']=value
            with self.assertRaises(ValueError):generate_template(cfg)
        self.cfg['workspace_bounds_base_m'][0]=[-.1,.1]
        with self.assertRaisesRegex(ValueError,'workspace'):generate_template(self.cfg)

    def test_rebase_uses_actual_xy_once_and_never_authorizes_execution(self):
        t=generate_template(self.cfg);A=np.array(t['key_poses']['observation']['tcp_matrix']);A[:2,3]+=[.01,-.02]
        moved=from_actual_observation(t,A)
        original=np.array(t['segments']['pregrasp_to_grasp'][-1]['tcp_matrix'])
        final=np.array(moved['segments']['pregrasp_to_grasp'][-1])
        np.testing.assert_allclose(final[:3,3]-original[:3,3],[.01,-.02,0])
        self.assertFalse(moved['execution_authorized'])

    def test_rebase_z_or_rotation_change_rejected(self):
        t=generate_template(self.cfg);A=np.array(t['key_poses']['observation']['tcp_matrix']);A[2,3]+=.01
        with self.assertRaisesRegex(ValueError,'Only XY'):from_actual_observation(t,A)
        A=np.array(t['key_poses']['observation']['tcp_matrix']);A[:3,:3]=np.eye(3)
        with self.assertRaisesRegex(ValueError,'orientation'):from_actual_observation(t,A)


if __name__=='__main__':unittest.main()
