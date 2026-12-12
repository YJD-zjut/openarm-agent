"""Discover production schemas over stdio without arming, bridge reads or tool execution."""
import asyncio
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from pathlib import Path
import sys
import tomllib
from jsonschema.validators import validator_for


async def main():
    config = tomllib.loads((Path.home()/".codex/openarm.config.toml").read_text())
    profile = config["mcp_servers"]["openarm_readonly"]
    if Path(profile["command"]) != Path(sys.executable):
        raise ValueError("Run with the adapter .venv/bin/python")
    args = ["-I", "-B", "-m", "openarm_mcp.server", "--bridge", "--skills", "--replay",
            "--grasp-preview", "--skill-execution"]
    if profile["args"] != args:
        raise ValueError("Inspect local profile before testing")
    for extra in ([], ["--robot-actions"], ["--scene"]):
        selected = args[:5]+extra if extra==["--scene"] else args+extra
        params = StdioServerParameters(command=sys.executable, args=selected)
        async with stdio_client(params) as streams:
            async with ClientSession(*streams) as session:
                await session.initialize()
                tools = {t.name:t.input_schema for t in (await session.list_tools()).tools}
                for schema in tools.values():
                    validator_for(schema).check_schema(schema)
                assert 'inspect_scene' in tools
                empty = await session.call_tool('inspect_scene',dict(operation='scene'))
                assert empty.structured_content['history']==[]
                status = (await session.call_tool("get_adapter_capabilities", {})).structured_content
                if not extra and "--text" in sys.argv:
                    replay=await session.call_tool("get_replay_observation",{"case_id":"target_identified"})
                    scene=await session.call_tool("inspect_scene",dict(operation="segment",
                        snapshot_id=replay.structured_content["snapshot_id"],camera="d415",description="red block"))
                    assert not scene.is_error,scene.structured_content
                    print(scene.structured_content["segmentation"])
        assert status.get("execution_armed",False) is False and status["robot"]["project"]=="OpenArm RUA V3.0"
        assert ("execute_robot_action" in tools) == ("--robot-actions" in extra)
        if extra==["--scene"]:
            assert not {"get_available_skills","prepare_grasp_preview","execute_skill"}.intersection(tools)
        print(len(tools), "schemas valid, unarmed")


if __name__ == "__main__":
    asyncio.run(asyncio.wait_for(main(), 30))
