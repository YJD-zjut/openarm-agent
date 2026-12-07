"""MCP integration without ROS, subprocess execution or camera connections."""
import asyncio
from types import SimpleNamespace
from unittest.mock import Mock
from mcp import types
from openarm_mcp.server import create_server
from openarm_mcp.observation_tools import ObservationTools
from test_observation_tools import MockReader


def test_combined_preparation_execution_preserves_fresh_observation(monkeypatch):
    observations=ObservationTools(reader=MockReader())
    post,_=observations.call('get_robot_snapshot',{'detail':'decision'})
    prepare=Mock(return_value={'status':'prepared','result':{'skill':'visual_align','bundle_id':'new_bundle'}})
    monkeypatch.setattr('openarm_mcp.skill_preparation.SkillPreparation.call',prepare)
    execution=SimpleNamespace(armed=True,call=Mock(return_value={
        'status':'succeeded','skill':'visual_align','bundle_id':'new_bundle','task_success':False}))
    server=create_server(observations,skill_execution=execution)
    async def run():
        handler=server.get_request_handler('tools/call').handler
        result=await handler(None,types.CallToolRequestParams(name='execute_grasp_attempt',arguments={
            'skill':'visual_align','snapshot_id':post['snapshot_id'],
            'assessment':{'target_still_applicable':True,'reason':'fixture review'}}))
        body=result.structured_content
        assert body['status']=='needs_agent_decision'
        assert body['completed_skills']==['visual_align']
        assert body['stage_result']['post_motion_observation']['snapshot_id']
        assert prepare.call_count==1
        execution.call.assert_called_once_with({'skill':'visual_align','bundle_id':'new_bundle'})
        assert 'revisions' in prepare.call_args.args[0]['assessment']
    asyncio.run(run())


def test_rejected_preparation_never_executes(monkeypatch):
    observations=ObservationTools(reader=MockReader())
    post,_=observations.call('get_robot_snapshot',{'detail':'decision'})
    monkeypatch.setattr('openarm_mcp.skill_preparation.SkillPreparation.call',
        lambda *args:{'status':'rejected','failure_reason':'collision'})
    execution=SimpleNamespace(armed=True,call=Mock())
    server=create_server(observations,skill_execution=execution)
    async def run():
        handler=server.get_request_handler('tools/call').handler
        result=await handler(None,types.CallToolRequestParams(name='execute_grasp_attempt',arguments={
            'skill':'approach','snapshot_id':post['snapshot_id'],
            'assessment':{'target_still_applicable':True,'reason':'fixture'}}))
        assert result.structured_content['status']=='needs_agent_decision'
        execution.call.assert_not_called()
    asyncio.run(run())
