"""Lean identity and observation contracts. No robot connections or actuators."""
import asyncio
from copy import deepcopy
from types import SimpleNamespace
from unittest.mock import Mock
import pytest
from mcp import types
from openarm_mcp.attempt_jobs import AttemptJobs
from openarm_mcp.errors import AdapterError
from openarm_mcp.run_context import RunContext
from openarm_mcp.snapshot_store import SnapshotStore


def result(status='needs_agent_decision'):
    return types.CallToolResult(content=[],structured_content={'status':status})


def test_implicit_identity_response_loss_and_explicit_next(tmp_path):
    async def run():
        jobs=AttemptJobs(tmp_path);calls=[]
        async def op():calls.append(1);return result()
        first=jobs.start_or_get(None,op);await jobs.wait(seconds=1)
        # Same parameters or DIFFERENT parameters cannot imply another action.
        async def other():calls.append(2);return result()
        assert jobs.start_or_get(None,other)['attempt_id']==first['attempt_id']
        second=jobs.start_or_get(None,other,after_operation=1);await jobs.wait(seconds=1)
        assert second['operation_number']==2 and calls==[1,2]
        restarted=AttemptJobs(tmp_path)
        assert restarted.start_or_get(None,other,after_operation=1)['attempt_id']==second['attempt_id']
        assert restarted.status()['attempt_id']==second['attempt_id']
        assert calls==[1,2]
    asyncio.run(run())


def test_running_or_unknown_owner_never_resubmits(tmp_path):
    async def run():
        jobs=AttemptJobs(tmp_path);gate=asyncio.Event();calls=[]
        async def op():calls.append(1);await gate.wait();return result()
        first=jobs.start_or_get(None,op);await asyncio.sleep(0)
        assert jobs.start_or_get(None,op,after_operation=1)['attempt_id']==first['attempt_id']
        lost=AttemptJobs(tmp_path)
        assert lost.start_or_get(None,op)['failure_type']=='owner_unavailable_no_replay'
        assert lost.start_or_get(None,op,after_operation=1)['failure_type']=='owner_unavailable_no_replay'
        gate.set();await jobs.wait(seconds=1)
        assert calls==[1]
    asyncio.run(run())


def test_unknown_domain_result_and_crash_before_record_keep_identity(tmp_path):
    async def run():
        jobs=AttemptJobs(tmp_path)
        async def op():return result('stopped')
        original=jobs.start_or_get(None,op);await jobs.wait(seconds=1)
        assert jobs.start_or_get(None,op,after_operation=1)['attempt_id']==original['attempt_id']
        # Simulate exclusive claim persisted but cursor/result not yet written.
        import json
        other=tmp_path/'other';other.mkdir()
        (other/'active.json').write_text(json.dumps({'attempt_id':'f'*32}))
        orphan=AttemptJobs(other)
        assert orphan.start_or_get(None,op)['failure_type']=='execution_state_unknown_no_replay'
    asyncio.run(run())


def test_cross_server_overlap_is_serialized(tmp_path):
    async def run():
        one=AttemptJobs(tmp_path);two=AttemptJobs(tmp_path);calls=[]
        async def op():calls.append(1);await asyncio.sleep(.01);return result()
        first=one.start_or_get(None,op)
        assert two.start_or_get(None,op)['attempt_id']==first['attempt_id']
        await one.wait(seconds=1)
        assert calls==[1]
    asyncio.run(run())


def context():
    store=SnapshotStore();sid=store.put({'d435':{'source':'robot_bridge','revision':'w'},'d415':{'source':'robot_bridge','revision':'g'}})
    return store,sid,RunContext(store)


def test_atomic_binding_uses_selected_frame_without_physical_defaults():
    store,sid,ctx=context();reader=SimpleNamespace(call=Mock())
    args=ctx.resolve('execute_grasp_attempt',{'skill':'approach','assessment':{'target_still_applicable':None,'reason':'unknown'},
        'task_observation':{'task_goal':'pick cube','target_assessments':{'d435':{'target_visible':True,'reason':'current image'}}}})
    ctx.bind_observation(args,reader)
    assert reader.call.call_args.args[1]['snapshot_id']==sid
    assert reader.call.call_args.args[1]['target_assessment']['revision']=='w'
    assert args['assessment']['target_still_applicable'] is None
    newer=store.put({'d435':{'source':'robot_bridge','revision':'new'}})
    args=ctx.resolve('execute_grasp_attempt',{'skill':'approach','assessment':{'target_still_applicable':None,'reason':'new'}})
    ctx.bind_observation(args,reader)
    assert args['snapshot_id']==newer and reader.call.call_count==1


def test_only_unique_same_snapshot_preview_is_automatic():
    store,sid,ctx=context()
    ctx.record('prepare_grasp_preview',{'snapshot_id':sid},{'candidate_generated':True,'preview_id':'first'})
    args={'skill':'approach','snapshot_id':sid};ctx.bind_preview(args);assert args['preview_id']=='first'
    ctx.record('prepare_grasp_preview',{'snapshot_id':sid},{'candidate_generated':True,'preview_id':'other'})
    with pytest.raises(AdapterError):ctx.bind_preview({'skill':'approach','snapshot_id':sid})
    newer=store.put({});args={'skill':'approach','snapshot_id':newer};ctx.bind_preview(args);assert 'preview_id' not in args


def test_real_mcp_auto_id_and_current_query(monkeypatch,tmp_path):
    from openarm_mcp.observation_tools import ObservationTools
    from openarm_mcp.server import create_server
    from test_observation_tools import MockReader
    original=AttemptJobs.__init__
    monkeypatch.setattr(AttemptJobs,'__init__',lambda self,path:original(self,tmp_path))
    observations=ObservationTools(reader=MockReader());observations.call('get_robot_snapshot',{})
    prepare=Mock(return_value={'status':'rejected','error':{'code':'preview_required','message':'Choose current geometry'}})
    monkeypatch.setattr('openarm_mcp.skill_preparation.SkillPreparation.call',prepare)
    reader=SimpleNamespace(stage_evidence=SimpleNamespace(current=lambda snap:{'phase':'local'}),call=Mock())
    execution=SimpleNamespace(armed=True,call=Mock())
    server=create_server(observations,skill_reader=reader,skill_execution=execution)
    async def run():
        handler=server.get_request_handler('tools/call').handler
        args={'skill':'approach','assessment':{'target_still_applicable':True,'reason':'current review'}}
        first=await handler(None,types.CallToolRequestParams(name='execute_grasp_attempt',arguments=args))
        final=await handler(None,types.CallToolRequestParams(name='get_grasp_attempt_status',arguments={}))
        assert final.structured_content['failure_type']=='preview_required'
        assert final.structured_content['operation_number']==1
        await handler(None,types.CallToolRequestParams(name='execute_grasp_attempt',arguments=args))
        assert prepare.call_count==1
        args['after_operation']=1
        await handler(None,types.CallToolRequestParams(name='execute_grasp_attempt',arguments=args))
        await handler(None,types.CallToolRequestParams(name='get_grasp_attempt_status',arguments={}))
        assert prepare.call_count==2
        execution.call.assert_not_called()
    asyncio.run(run())


def test_approach_comparison_retires_only_previous_approach():
    ctx=RunContext(Mock())
    reader=SimpleNamespace(prepared_contexts={})
    for skill in ('approach','lift'):
        row={'skill':skill,'bundle_id':skill+'_old'}
        ctx.record('prepare_skill_execution',{'snapshot_id':skill},{'status':'prepared','result':row})
        reader.prepared_contexts[skill]=row
    ctx.supersede_approach(reader)
    assert set(reader.prepared_contexts)=={'lift'}
    assert ctx.resolve('execute_skill',{'skill':'lift'})['bundle_id']=='lift_old'
    for args in ({'skill':'approach'},{'skill':'approach','bundle_id':'approach_old'}):
        with pytest.raises(AdapterError):
            ctx.resolve('execute_skill',args)
    ctx.record('prepare_skill_execution',{'snapshot_id':'s'},
               {'status':'prepared','result':{'skill':'approach','bundle_id':'new'}})
    assert ctx.resolve('execute_skill',{'skill':'approach'})['bundle_id']=='new'
    with pytest.raises(AdapterError):
        ctx.resolve('execute_skill',{'skill':'approach','bundle_id':'approach_old'})
