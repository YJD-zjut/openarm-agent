"""Actual E1 request replay at production MCP handler; mock preparation, no robot."""
import asyncio,json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock
import pytest
from mcp import types
from openarm_mcp.attempt_jobs import AttemptJobs
from openarm_mcp.errors import AdapterError


def test_real_calls_6_8_prevalidated_and_legacy_error_recoverable(monkeypatch,tmp_path):
    from openarm_mcp.server import create_server
    from openarm_mcp.observation_tools import ObservationTools
    from test_observation_tools import MockReader
    original=AttemptJobs.__init__
    monkeypatch.setattr(AttemptJobs,'__init__',lambda self,path:original(self,tmp_path))
    obs=ObservationTools(reader=MockReader());obs.call('get_robot_snapshot',{})
    prepare=Mock(return_value={'status':'rejected','error':{'code':'preview_required','message':'fixture prepare reached'}})
    monkeypatch.setattr('openarm_mcp.skill_preparation.SkillPreparation.call',prepare)
    reader=SimpleNamespace(stage_evidence=SimpleNamespace(current=lambda snap:{'phase':'local'}),call=Mock())
    execution=SimpleNamespace(armed=True,call=Mock())
    server=create_server(obs,skill_reader=reader,skill_execution=execution)
    data=json.loads((Path(__file__).parent/'fixtures/v25_e1_calls_6_8.json').read_text())
    async def run():
        handler=server.get_request_handler('tools/call').handler
        bad=data['calls'][0]['arguments'];fixed=data['calls'][2]['arguments']
        rejected=await handler(None,types.CallToolRequestParams(name='execute_grasp_attempt',arguments=bad))
        assert rejected.structured_content['dispatch_state']=='not_dispatched'
        assert not (tmp_path/'active.json').exists() and not (tmp_path/'current.json').exists()
        prepare.assert_not_called()
        # Restore the exact OLD failed operation, preserving identity and result.
        jobs=AttemptJobs(tmp_path);identity='a'*32
        jobs.save(identity,{'status':'finished','attempt_id':identity,'operation_number':1,
            'result':types.CallToolResult(content=[],structured_content={
                'status':'stopped','failure_type':'invalid_attempt_skill'}).model_dump(mode='json')})
        (tmp_path/'current.json').write_text(json.dumps({'attempt_id':identity,'operation_number':1}))
        resumed=await handler(None,types.CallToolRequestParams(name='execute_grasp_attempt',arguments=fixed))
        assert resumed.structured_content['operation_number']==2
        await handler(None,types.CallToolRequestParams(name='get_grasp_attempt_status',arguments={}))
        prepare.assert_called_once();execution.call.assert_not_called()
        repeated=await handler(None,types.CallToolRequestParams(name='execute_grasp_attempt',arguments=fixed))
        assert repeated.structured_content['operation_number']==2
        assert prepare.call_count==1
        old=jobs.status(identity)
        assert old['result']['structured_content']['failure_type']=='invalid_attempt_skill'
        tools=(await server.get_request_handler('tools/list').handler(None,None)).model_dump(mode='json')
        schemas={t['name']:t['input_schema'] for t in tools['tools']}
        assert all('candidate_carry_supported' in t['description'] for t in tools['tools']
                   if t['name'] in ('prepare_skill_execution','execute_grasp_attempt'))
        for name in ('prepare_skill_execution','execute_grasp_attempt'):
            assert 'candidate_carry_supported' in schemas[name]['properties']['assessment']['properties']
    asyncio.run(run())


@pytest.mark.parametrize('body',[{'status':'unknown'}, {'status':'stopped','motion_attempted':True},
    {'status':'stopped','failure_type':'invalid_attempt_skill','motion_attempted':True},
    {'status':'stopped','stage_result':{'status':'unknown'}}, {'status':'stopped','failure_type':'guard_fault'}])
def test_stopped_motion_and_unknown_never_get_successor(tmp_path,body):
    async def run():
        jobs=AttemptJobs(tmp_path);calls=[]
        async def op():calls.append(1);return types.CallToolResult(content=[],structured_content=body)
        first=jobs.start_or_get(None,op);await jobs.wait(seconds=1)
        again=jobs.start_or_get(None,op,after_operation=1)
        assert again['attempt_id']==first['attempt_id'] and calls==[1]
    asyncio.run(run())


def test_lift_wrong_field_gives_actual_field_not_automatic_assessment():
    from openarm_mcp.skill_preparation import SkillPreparation
    p=SkillPreparation(None)
    with pytest.raises(AdapterError,match='assessment.candidate_carry_supported'):
        p.call({'skill':'lift','snapshot_id':'a'*32,'assessment':{'revisions':{},
            'target_still_applicable':True,'reason':'fixture','candidate_carry':True}})


def test_lift_missing_evidence_returns_actionable_hint_and_retains_gate(tmp_path,monkeypatch):
    from test_continuation import worker
    w=worker();scene={'world':{'collision_objects':[]},'robot_state':{'attached_collision_objects':[]}}
    backend=SimpleNamespace(read=lambda:scene)
    with pytest.raises(ValueError,match='receipt_bound_candidate_carry_required') as error:
        w.confirm_attachment(backend,{}, {},tmp_path)
    result=w.preparation_rejection(tmp_path,error.value)
    assert result['hardware_commands']==0 and result['assessment_field']=='candidate_carry_supported'
    assert 'assessment.candidate_carry_supported=true' in result['next_step']
    # Correct assessment still cannot bypass missing genuine grasp stage/receipt.
    monkeypatch.setattr('openarm_mcp.stage_evidence.StageEvidence.current',lambda self:{'phase':'local'})
    with pytest.raises(ValueError,match='receipt_bound_candidate_carry_required'):
        w.confirm_attachment(backend,{}, {'candidate_carry_supported':True},tmp_path)
    # With real receipt shape, proceed into ORIGINAL geometry admission; absence
    # of current world geometry remains a concrete rejection, not invented data.
    monkeypatch.setattr('openarm_mcp.stage_evidence.StageEvidence.current',lambda self:{
        'phase':'closed','receipt':{'skill':'grasp','bundle_id':'fixture'}})
    original=w.read
    monkeypatch.setattr(w,'read',lambda p: {'evidence':{'outcome':{'state':'unknown'}}}
        if str(p).endswith('execution/result.json') else original(p))
    with pytest.raises(ValueError,match='actual_contact_candidate_receipt_required'):
        w.confirm_attachment(backend,{}, {'candidate_carry_supported':True},tmp_path)
    monkeypatch.setattr(w,'read',lambda p: {'evidence':{'outcome':{'state':'contact_candidate'}}}
        if str(p).endswith('execution/result.json') else original(p))
    with pytest.raises(ValueError,match='current_world_target_geometry_missing_or_duplicate'):
        w.confirm_attachment(backend,{}, {'candidate_carry_supported':True},tmp_path)
