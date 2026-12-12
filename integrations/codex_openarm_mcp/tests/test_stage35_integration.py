"""True local MCP protocol + historical geometry, no ROS or GPT in these tests."""
import asyncio
from pathlib import Path
import sys
from mcp import ClientSession,StdioServerParameters
from mcp.client.stdio import stdio_client
import anyio
import pytest
from openarm_mcp.grasp_preview import GraspPreview
from openarm_mcp.errors import AdapterError


def test_missing_fields_and_bbox_format_errors_are_specific():
    import numpy as np
    g=object.__new__(GraspPreview);g.np=np
    with pytest.raises(AdapterError) as e:g.call('prepare_grasp_preview',{})
    assert 'object_id' in e.value.message and 'bbox_1000' in e.value.message
    with pytest.raises(AdapterError) as e:g.call('prepare_grasp_preview',dict(snapshot_id='x',camera_name='d415',object_id='red_cube',strategy='auto',bbox_1000=[800,10,100,20]))
    assert '[x_min,y_min,x_max,y_max]' in e.value.message


def test_real_sdk_stdio_geometry_has_no_action_tools(tmp_path):
    async def run():
        p=StdioServerParameters(command=sys.executable,args=['-I','-B','-m','openarm_mcp.server','--bridge','--skills','--replay','--grasp-preview'])
        with (tmp_path/'stderr').open('w') as err:
            with anyio.fail_after(30):
                async with stdio_client(p,errlog=err) as streams:
                    async with ClientSession(*streams) as session:
                        await session.initialize();catalog=await session.list_tools()
                        assert len(catalog.tools)==13
                        assert not any(t.name in ['grasp','execute','submit','open_gripper'] for t in catalog.tools)
                        obs=await session.call_tool('get_replay_observation',{'case_id':'target_identified'})
                        view=await session.call_tool('inspect_scene',dict(operation='view',snapshot_id=obs.structured_content['snapshot_id'],camera='d415'))
                        assert view.structured_content['source']['source']=='replay'
                        args=dict(snapshot_id=obs.structured_content['snapshot_id'],camera_name='d415',object_id='red_cube',strategy='auto',bbox_1000=[500,500,780,800])
                        result=await session.call_tool('prepare_grasp_preview',args)
                        b=result.structured_content
                        assert b['candidate_generated'] and len(b['candidates'])==36
                        assert not b['geometry_validated'] and not b['ready_for_execution']
                        invalid=await session.call_tool('prepare_grasp_preview',{})
                        assert invalid.is_error and 'object_id' in invalid.structured_content['error']['message']
                        await session.send_ping()
    asyncio.run(run())
