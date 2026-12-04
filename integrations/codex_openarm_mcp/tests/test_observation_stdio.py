"""Actual MCP stdio + explicitly MOCKED BridgeReader, never a live robot."""
import asyncio
import base64
from pathlib import Path
import sys

import anyio
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from openarm_mcp.contracts import OBSERVATION_TOOL_NAMES, TOOL_NAMES


def test_mcp_observation_tools_and_binary_resource_with_mock_reader(tmp_path):
    tests_dir = Path(__file__).resolve().parent
    launcher = f'''
import sys
sys.path.insert(0, {str(tests_dir)!r})
from test_bridge_reader import payload
from openarm_mcp.observation_decode import decode_observation
import openarm_mcp.observation_tools as module
from openarm_mcp.server import main
class MockReader:
    def read(self, camera):
        return decode_observation(payload(camera), camera, source="mock_fixture")
service = module.ObservationTools(reader=MockReader())
module.ObservationTools = lambda: service
raise SystemExit(main(["--bridge"]))
'''
    async def exercise():
        with (tmp_path / "stderr.log").open("w") as err:
            with anyio.fail_after(20):
                async with stdio_client(StdioServerParameters(command=sys.executable,
                    args=["-I", "-c", launcher]), errlog=err) as streams:
                    async with ClientSession(*streams) as client:
                        await client.initialize()
                        assert {t.name for t in (await client.list_tools()).tools} == set(TOOL_NAMES + OBSERVATION_TOOL_NAMES)
                        snap = await client.call_tool("get_robot_snapshot", {})
                        assert not snap.is_error
                        assert snap.structured_content["frames"]["d435"]["source"] == "mock_fixture"
                        sid = snap.structured_content["snapshot_id"]
                        image = await client.call_tool("get_camera_image", {"camera_name": "D415", "snapshot_id": sid})
                        assert any(c.type == "image" for c in image.content)
                        depth = await client.call_tool("get_camera_depth", {"camera_name": "D435", "snapshot_id": sid})
                        resource = await client.read_resource(depth.structured_content["resource_uri"])
                        assert len(base64.b64decode(resource.contents[0].blob)) == 48
                        for name in ("get_camera_intrinsics", "get_robot_state"):
                            result = await client.call_tool(name, {"camera_name": "D435", "snapshot_id": sid})
                            assert not result.is_error
                        assert (await client.call_tool("close_gripper", {})).is_error
                        assert (await client.call_tool("get_camera_image", {"camera_name": "D435", "url": "http://evil"})).is_error
    asyncio.run(exercise())
