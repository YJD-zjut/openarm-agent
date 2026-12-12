"""Discover production schemas over stdio without arming or reading live robot data."""
import asyncio
import json
import os
import subprocess
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from pathlib import Path
import sys
import tomllib
from jsonschema.validators import validator_for


async def main():
    home = Path(os.environ.get("CODEX_HOME") or Path.home()/".codex")
    config = tomllib.loads((home/"openarm.config.toml").read_text())
    profile = config["mcp_servers"]["openarm_readonly"]
    if Path(profile["command"]) != Path(sys.executable):
        raise ValueError("Run with the adapter .venv/bin/python")
    args = ["-I", "-B", "-m", "openarm_mcp.server", "--bridge", "--skills", "--replay",
            "--grasp-preview", "--skill-execution"]
    if profile["args"] != args:
        raise ValueError("Inspect local profile before testing")
    if "--cli" in sys.argv:
        cli = sys.argv[sys.argv.index("--cli")+1]
        version = subprocess.check_output([cli,"--version"],text=True,timeout=10)
        # Capture locally. Never print MCP transport environment or credentials.
        resolved = json.loads(subprocess.check_output(
            [cli,"--profile","openarm","--disable","shell_tool","mcp","get",
             "openarm_readonly","--json"],timeout=10))
        transport = resolved["transport"]
        if (not resolved["enabled"] or transport["command"] != profile["command"]
                or transport["args"] != args or resolved.get("disabled_tools")
                or set(resolved["enabled_tools"]) != set(profile["enabled_tools"])):
            raise ValueError("CLI profile differs from the unarmed station profile")
        print(version.strip(), "openarm profile model:",config["model"],
              "enabled tools:",len(resolved["enabled_tools"]))
    for extra in ([], ["--robot-actions"], ["--scene"]):
        selected = args[:5]+extra if extra==["--scene"] else args+extra
        params = StdioServerParameters(command=sys.executable, args=selected)
        async with stdio_client(params) as streams:
            async with ClientSession(*streams) as session:
                await session.initialize()
                tools = {t.name:t.input_schema for t in (await session.list_tools()).tools}
                if not extra and not set(profile["enabled_tools"]).issubset(tools):
                    raise ValueError("Profile references unregistered MCP tools")
                for schema in tools.values():
                    validator_for(schema).check_schema(schema)
                assert 'inspect_scene' in tools
                discovery = tools['inspect_scene']
                assert 'oneOf' not in discovery
                assert {'grasp_geometry','segment_many'} <= set(discovery['properties']['operation']['enum'])
                bad = await session.call_tool('inspect_scene',dict(operation='grasp_geometry'))
                assert bad.is_error
                empty = await session.call_tool('inspect_scene',dict(operation='scene'))
                assert empty.structured_content['history']==[]
                status = (await session.call_tool("get_adapter_capabilities", {})).structured_content
                if not extra and "--text" in sys.argv:
                    replay=await session.call_tool("get_replay_observation",{"case_id":"target_identified"})
                    scene=await session.call_tool("inspect_scene",dict(operation="segment",
                        snapshot_id=replay.structured_content["snapshot_id"],camera="d415",description="red block"))
                    assert not scene.is_error,scene.structured_content
                    print(scene.structured_content["segmentation"])
                    uid = scene.structured_content['measurements'][0]['measurement_id']
                    grasp = await session.call_tool('inspect_scene',dict(operation='grasp_geometry',measurement_id=uid))
                    assert not grasp.is_error,grasp.structured_content
                    assert grasp.structured_content['execution_authorized'] is False
                    print(grasp.structured_content['status'])
        assert status.get("execution_armed",False) is False and status["robot"]["project"]=="OpenArm RUA V3.0"
        assert ("execute_robot_action" in tools) == ("--robot-actions" in extra)
        if extra==["--scene"]:
            assert not {"get_available_skills","prepare_grasp_preview","execute_skill"}.intersection(tools)
        print(len(tools), "schemas valid, unarmed")


if __name__ == "__main__":
    asyncio.run(asyncio.wait_for(main(), 30))
