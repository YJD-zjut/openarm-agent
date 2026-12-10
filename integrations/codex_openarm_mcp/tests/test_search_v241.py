import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock,patch
import pytest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'execution_worker'))
from candidate_search import search_levels,candidate_states
from task_runtime.moveit_port import MoveItPlanningPort


def test_preference_changes_peer_order_without_removing_other_face():
    from test_search_v24 import candidate
    rows=[candidate(0,'minor',30),candidate(1,'minor',45),candidate(2,'major')]
    first,second=search_levels(rows,[1])
    assert first==[1,2] and second==[0]


def test_duplicate_and_unconfirmed_are_distinct_from_failures():
    states=candidate_states([0,1,2,3,4],[{'candidate_index':0,'result':{'status':'failed'}},
        {'candidate_index':2,'result':{'planning_request_unconfirmed':True}},
        {'candidate_index':4,'result':{'error':'search_budget_exhausted'}}],
        [{'index':1,'equivalent_checked_index':0}],[3])
    assert states=={'0':'search_failed','1':'duplicate_skipped','2':'planning_unconfirmed','3':'deferred','4':'budget_exhausted'}


def test_timeout_cancels_server_goal_without_claiming_termination():
    port=object.__new__(MoveItPlanningPort)
    port.settings={'planning_timeout_s':10}
    port._wait=Mock(side_effect=TimeoutError('search_budget_exhausted'))
    handle=Mock()
    handle.cancel_goal_async.return_value.done.return_value=False
    with pytest.raises(TimeoutError):
        port._planning_result(handle)
    handle.cancel_goal_async.assert_called_once()
    assert port.planning_request_unconfirmed
    assert port.planning_cancellation=={'requested':True,'server_termination_confirmed':False,'response_received':False}


def test_other_camera_uses_search_elapsed_not_worker_setup_time():
    import json
    from test_task_preparation import request,snapshot
    from openarm_mcp.skill_preparation import SkillPreparation
    store=Mock();store.get.return_value=snapshot()
    reader=Mock();reader.prepared_contexts={}
    reader.stage_evidence.current.return_value={'phase':'local','stage_token':'t'}
    reader.call.return_value={'phase':'local','physical_phase':'local','task_context':{'phase':'local','stage_token':'t','visual_assessment':{'camera_name':'d435','target_visible':True},'evidence':{'local_target_visible':True}}}
    primary={'snapshot_id':'a'*32,'preview_id':'p','candidates':[{'candidate_id':'p:0','strategy':'oblique'}],
             'dual_camera_evidence':{'per_camera':{'d415':{'preview_id':'other','candidate_generated':True}}}}
    other={'snapshot_id':'a'*32,'preview_id':'other','candidates':[{'candidate_id':'other:0','strategy':'oblique'}]}
    previews=SimpleNamespace(previews={'p':(primary,[]),'other':(other,[])})
    failure={'status':'rejected','candidate_results':[{}],'search':{'elapsed_seconds':20},'checked_candidate_ids':['p:0']}
    success={'status':'prepared','result':{'skill':'approach','bundle_id':'fresh'}}
    with patch('openarm_mcp.skill_preparation.subprocess.run',side_effect=[
            SimpleNamespace(returncode=0,stdout=json.dumps(failure)),
            SimpleNamespace(returncode=0,stdout=json.dumps(success))]) as worker:
        SkillPreparation(store,reader,armed=True,grasp_preview=previews).call(
            request(skill='approach',parent_bundle_id='parent',preview_id='p',search_scope='task'))
    calls=[json.loads(c.kwargs['input']) for c in worker.call_args_list]
    assert calls[0]['search_budget_seconds']==90
    assert calls[1]['search_budget_seconds']==70


def test_unconfirmed_plan_never_submits_other_camera():
    # The production no-followup condition is also exercised through the SDK path.
    import json
    from test_task_preparation import request,snapshot
    from openarm_mcp.skill_preparation import SkillPreparation
    store=Mock();store.get.return_value=snapshot()
    reader=Mock();reader.prepared_contexts={}
    reader.stage_evidence.current.return_value={'phase':'local','stage_token':'t'}
    reader.call.return_value={'phase':'local','physical_phase':'local','task_context':{'phase':'local','stage_token':'t','visual_assessment':{'camera_name':'d435','target_visible':True},'evidence':{'local_target_visible':True}}}
    preview={'snapshot_id':'a'*32,'preview_id':'p','candidates':[{'candidate_id':'p:0','strategy':'oblique'}]}
    failure={'status':'rejected','candidate_results':[{}],'search':{'planning_request_unconfirmed':True},'checked_candidate_ids':[]}
    with patch('openarm_mcp.skill_preparation.subprocess.run',return_value=SimpleNamespace(returncode=0,stdout=json.dumps(failure))) as worker:
        tool=SkillPreparation(store,reader,armed=True,grasp_preview=SimpleNamespace(previews={'p':(preview,[])}))
        result=tool.call(request(skill='approach',parent_bundle_id='parent',preview_id='p',search_scope='task'))
    assert worker.call_count==1 and not tool.failed_candidates.get(('a'*32,'p'))
    assert result['status']=='rejected'
