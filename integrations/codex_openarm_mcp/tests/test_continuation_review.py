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
