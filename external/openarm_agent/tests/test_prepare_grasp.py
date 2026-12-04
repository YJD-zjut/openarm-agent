import numpy as np
from planning.prepare_grasp import prepare_grasp, backproject_target


def test_topdown_preview_and_jaw_clearance():
    x, y = np.meshgrid(np.linspace(.275, .325, 31), np.linspace(-.025, .025, 31))
    cloud = np.c_[x.ravel(), y.ravel(), np.full(x.size, .05)]
    cfg = dict(physical_jaw_geometry_verified=True, table_z_m=0., block_size_m=.05,
               minimum_jaw_clearance_m=.003, horizontal_placement_uncertainty_m=.002,
               measured_inner_opening_m=.080, current_closing_axis_base=[1,0,0],
               table_bounds_xy_m=[[0,1],[-.5,.5]], table_thickness_m=.04,
               tcp_to_contact_center_m=[0,0,.01], contact_center_measurement_note='synthetic',
               tool_bounds_tcp_m=[[-.03,.03],[-.05,.05],[-.10,.022]],
               workspace_bounds_base_m=[[.1,.7],[-.5,.5],[0,.6]],
               minimum_table_clearance_m=.005, descent_waypoint_spacing_m=.005,
               approach_axis_tcp=[0,0,1], closing_axis_tcp=[0,1,0],
               observation_contact_height_above_table_m=.2, pregrasp_contact_height_above_table_m=.10,
               lift_contact_height_above_table_m=.15, base_frame='openarm_body_link0',
               tcp_link='openarm_right_hand_tcp',
               left_finger_box_m=[[-.01,.01],[.04,.05],[-.02,.01]],
               right_finger_box_m=[[-.01,.01],[-.05,-.04],[-.02,.01]])
    result = prepare_grasp(cloud,cfg,revision='r1',geometry_verified=True)
    assert result['status']=='preview',result
    assert not result['execution_authorized']
    grasp = np.array(result['key_poses']['grasp']['tcp_matrix'])
    np.testing.assert_allclose(grasp[:3,2],[0,0,-1])
    np.testing.assert_allclose(grasp[:3,1],[1,0,0],atol=1e-5)
    np.testing.assert_allclose(grasp[:3,3]+grasp[:3,:3]@[0,0,.01],[.3,0,.025],atol=1e-5)
    assert prepare_grasp(cloud,{**cfg,'measured_inner_opening_m':.05},revision='r1',geometry_verified=True)['reason']=='insufficient_measured_jaw_opening'
    assert prepare_grasp(cloud,cfg,revision='r1',geometry_verified=False)['status']=='observe'
    assert prepare_grasp(cloud,{**cfg,'left_finger_box_m':[[-.01,.01],[.01,.05],[-.02,.01]]},revision='r1',geometry_verified=True)['reason']=='finger_descent_overlaps_cube'


def test_backproject_plane():
    d=np.full((30,40),.2)
    meta={'intrinsics':dict(width=40,height=30,fx=100,fy=100,ppx=20,ppy=15,coeffs=[0]*5),
          'depth_from_color':dict(z_row=[0,0,1],z_translation_m=0)}
    cloud=backproject_target(d,meta,[[8,8],[32,8],[32,24],[8,24]])
    np.testing.assert_allclose(cloud[:,2],.2)


def test_agent_grasp_preview_never_submits(tmp_path):
    from openarm_agent.visual_task import run_visual_task
    from tests_support_visual import fixture_snapshot

    class Bridge:
        def observe(self, *, timeout):
            return fixture_snapshot('d435')

        def submit(self, request, *, timeout):
            raise AssertionError('Preview must never submit motion')

    class Backend:
        last_call = None

        def complete(self, prompt, **kwargs):
            assert 'prepare_grasp' in prompt
            return dict(skill='prepare_grasp', target_id='red_block', visible=True,
                        center_1000=[500, 500], reason='fixture'), 0

    def preview(snapshot, center):
        assert center == [319.5, 239.5]
        return dict(status='observe', revision=snapshot.revision,
                    reason='camera_to_base_unverified', execution_authorized=False)

    result = run_visual_task('抓取红块', Bridge(), Backend(), None, tmp_path/'run',
                             grasp_preview=preview, initial_phase='local')
    assert result['outcome'] == 'observe_required'
    assert result['cycles'][0]['grasp_preview']['reason'] == 'camera_to_base_unverified'
    assert result['hardware_motion_calls'] == 0


def test_grasp_readiness_binds_pose_and_revision():
    from openarm_agent.skill_graph import grasp_admission
    from planning.prepare_grasp import assess_grasp_readiness

    grasp = np.eye(4)
    preview = {'status': 'preview', 'revision': 'paired',
               'key_poses': {'grasp': {'tcp_matrix': grasp.tolist()}}}
    limits = {'position_tcp_m': [.005, .004, .006], 'rotation_deg': 5}
    readiness = assess_grasp_readiness(preview, grasp, revision='paired', limits=limits)
    assert grasp_admission(revision='paired', readiness=readiness, closure_state='open') == (True, None)
    shifted = grasp.copy()
    shifted[1, 3] = .008
    outside = assess_grasp_readiness(preview, shifted, revision='paired', limits=limits)
    assert outside['reason'] == 'not_in_closing_region'
    assert not assess_grasp_readiness(preview, grasp, revision='stale', limits=limits)['ready_to_close']
    assert not grasp_admission(revision='paired', readiness=readiness, closure_state='issued')[0]
