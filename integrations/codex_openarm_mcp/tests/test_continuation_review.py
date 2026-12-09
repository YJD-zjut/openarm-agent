from types import SimpleNamespace
from unittest.mock import Mock
from openarm_mcp.continuation_review import review_transition


def test_real_snapshot_review_does_not_certify_unknown_jaws():
    jaws={'two_jaw_geometry_verified':None,'grasp_ready':None}
    snapshot={'snapshot_id':'new','decision_evidence':{'closure_geometry_review':jaws}}
    store=SimpleNamespace(get=lambda identity:snapshot)
    stage=SimpleNamespace(current=lambda snap:{'phase':'aligned','receipt':{'bundle_id':'v'}})
    preparation=SimpleNamespace(review=Mock(return_value={'status':'target_review'}))
    result=review_transition('grasp',{'status':'succeeded','bundle_id':'v',
        'post_motion_observation':{'snapshot_id':'new'}},store,stage,preparation)
    assert result['auto'] is False
    assert result['closure_geometry_review']==jaws
    preparation.review.assert_called_once()


def test_mismatched_stage_cannot_continue():
    preparation=SimpleNamespace(review=Mock())
    result=review_transition('lift',{'status':'succeeded','bundle_id':'g',
        'post_motion_observation':{'snapshot_id':'new'}},
        SimpleNamespace(get=lambda identity:{}),
        SimpleNamespace(current=lambda snap:{'phase':'unknown'}),preparation)
    assert result['auto'] is False
    assert result['reason']=='current_stage_receipt_mismatch'
    preparation.review.assert_not_called()


def target_fixture():
    frames={camera:{'source':'robot_bridge','valid':True,'revision':camera+'_new',
        'robot_evidence':{'tcp_pose':{'source':'fixture encoder FK'},'gripper':{'positions':[.02]}}}
        for camera in ('d415','d435')}
    return {'snapshot_id':'new','frames':frames,'decision_evidence':{
        'reference':{'source':'recorded_current_task_observation','replay':False,
            'bundle_id':'g','geometry':{'target_id':'red_cube'},
            'conditional_current_tcp_relations':{'d415':{'paired_revision':'d415_new',
                'target_bounds_tcp_m_if_object_unchanged':[[-.025]*3,[.025]*3]}}},
        'camera_evidence':{'d415':{'valid':True,'revision':'d415_new','visible_red_surface':{
            'touches_image_border':False,'tcp_xyz_percentiles_m':[[-.01]*3,[0]*3,[.01]*3]}}}}}


def test_current_depth_supports_applicability_without_grasp_confirmation():
    from openarm_mcp.continuation_review import target_assessment
    result=target_assessment(target_fixture(),{'bundle_id':'g'})
    assert result['target_still_applicable'] is True
    assert 'grasp_ready' not in result
    assert 'grasp_confirmed' not in result


def test_outside_depth_unknown_or_old_identity_cannot_be_promoted():
    from openarm_mcp.continuation_review import target_assessment
    snapshot=target_fixture()
    snapshot['decision_evidence']['camera_evidence']['d415']['visible_red_surface']['tcp_xyz_percentiles_m'][2][0]=.04
    assert target_assessment(snapshot,{'bundle_id':'g'}) is None


def recorded_contact():
    import json
    from pathlib import Path
    return json.loads((Path(__file__).parent/'fixtures/v2_contact_transition_20261208.json').read_text())


def test_actual_mcp_contact_receipt_can_admit_verification_lift():
    data=recorded_contact();preparation=SimpleNamespace(review=Mock())
    result=review_transition('lift',data['receipt'],SimpleNamespace(get=lambda _:data['snapshot']),
        SimpleNamespace(current=lambda _:data['stage']),preparation)
    assert result['auto'] is True
    assert result['assessment']['candidate_carry_supported'] is True
    assert result['assessment']['grasp_confirmed'] is False
    preparation.review.assert_not_called()


def test_candidate_lift_still_requires_contact_occupancy_and_unchanged_pose():
    from openarm_mcp.continuation_review import target_assessment
    from copy import deepcopy
    original=recorded_contact()
    for condition in ('contact','occupancy','arm_motion','measurements'):
        data=deepcopy(original);snapshot=data['snapshot'];receipt=data['receipt']
        if condition=='contact':receipt['attempt_decision']['skill_receipt']['execution_feedback']['evidence']['outcome']['state']='unknown'
        if condition=='occupancy':snapshot['decision_evidence']['decision_summary']['d415']['red_surface']['tcp_xyz_percentiles_m'][1][0]=9.
        if condition=='arm_motion':snapshot['frames']['d415']['components']['joint_state']['position'][0]+=.02
        if condition=='measurements':del snapshot['frames']['d435']['robot_evidence']['gripper']
        assert target_assessment(snapshot,receipt,contact_candidate=True) is None
    assert target_assessment(target_fixture(),{'bundle_id':'old'}) is None
    snapshot=target_fixture()
    del snapshot['frames']['d435']['robot_evidence']['gripper']
    assert target_assessment(snapshot,{'bundle_id':'g'}) is None
