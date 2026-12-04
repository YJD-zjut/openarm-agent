"""Real local SDK/stdio processes; no RobotBridge, robot, ROS or GPT backend."""
import asyncio
import json
import os
from pathlib import Path
import subprocess
import sys

import anyio
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
import pytest

ROOT = Path(__file__).resolve().parents[1]
SRC = str(ROOT / "src")
ENV = {"PATH": os.defpath, "PYTHONPATH": SRC, "PYTHONDONTWRITEBYTECODE": "1"}
NAMES = {"get_adapter_status", "get_adapter_capabilities"}


@pytest.mark.parametrize("restart", range(3))
def test_sdk_client_connect_discover_call_and_close(tmp_path, restart):
    async def exercise():
        params = StdioServerParameters(command=sys.executable,
                                       args=["-I", "-m", "openarm_mcp.server"], env=ENV, cwd=ROOT)
        with (tmp_path / "stderr.log").open("w+") as err:
            with anyio.fail_after(15):
                async with stdio_client(params, errlog=err) as streams:
                    async with ClientSession(*streams) as session:
                        await session.initialize()
                        catalog = await session.list_tools()
                        assert {tool.name for tool in catalog.tools} == NAMES
                        for tool in catalog.tools:
                            assert tool.input_schema["additionalProperties"] is False
                            assert tool.annotations.read_only_hint is True
                            result = await session.call_tool(tool.name, {})
                            assert not result.is_error
                            assert result.structured_content["stage"] == "3.1"
                        rejected = await session.call_tool("close_gripper", {})
                        assert rejected.is_error
                        await session.send_ping()
                        assert not (await session.call_tool("get_adapter_status", {})).is_error
            err.seek(0)
            assert "no robot backend" in err.read()
    asyncio.run(exercise())


def rpc(request_id, method, params=None):
    value = {"jsonrpc": "2.0", "id": request_id, "method": method}
    if params is not None:
        value["params"] = params
    return value


def test_raw_stdio_only_contains_protocol_and_survives_tool_exception():
    # Inject ONE mock implementation failure into a test server process.
    # No failure-injection option is present in the production server or config.
    launcher = '''
from openarm_mcp.server import main, robot
original = robot.get_adapter_status
count = 0
def fail_once():
    global count
    count += 1
    if count == 1:
        print("MOCK_DEBUG_NOISE")
        raise RuntimeError("SECRET_SENTINEL")
    return original()
robot.get_adapter_status = fail_once
raise SystemExit(main())
'''
    p = subprocess.Popen([sys.executable, "-I", "-c", launcher], stdin=subprocess.PIPE,
                         stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=ENV, text=True)
    import queue
    import threading
    lines = queue.Queue()
    received = []
    def read():
        for line in p.stdout:
            lines.put(line)
        lines.put(None)
    worker = threading.Thread(target=read, daemon=True)
    worker.start()
    def send(message):
        p.stdin.write(json.dumps(message) + "\n")
        p.stdin.flush()
    def response(request_id):
        while True:
            line = lines.get(timeout=10)
            assert line is not None, "Server exited before replying"
            message = json.loads(line)  # Every stdout line MUST be protocol JSON.
            assert message["jsonrpc"] == "2.0"
            received.append(message)
            if message.get("id") == request_id:
                return message
    try:
        send(rpc(1, "initialize", {"protocolVersion": "2025-06-18", "capabilities": {},
                                   "clientInfo": {"name": "readonly-test", "version": "1"}}))
        assert "result" in response(1)
        send({"jsonrpc": "2.0", "method": "notifications/initialized"})
        send(rpc(2, "tools/list", {}))
        assert {t["name"] for t in response(2)["result"]["tools"]} == NAMES
        send(rpc(3, "tools/call", {"name": "get_adapter_status", "arguments": {}}))
        assert response(3)["result"]["isError"] is True
        send(rpc(4, "tools/call", {"name": "get_adapter_status",
                                   "arguments": {"api_key": "SECRET_SENTINEL"}}))
        assert response(4)["result"]["isError"] is True
        send(rpc(5, "tools/call", {"name": "get_adapter_status", "arguments": ["SECRET_SENTINEL"]}))
        assert "error" in response(5)
        send(rpc(6, "tools/call", {"name": "get_adapter_status", "arguments": {}}))
        assert response(6)["result"]["isError"] is False
        send(rpc(7, "execute_trajectory", {}))
        assert "error" in response(7)
        send(rpc(8, "ping", {}))
        assert "result" in response(8)
        p.stdin.close()
        assert p.wait(timeout=10) == 0
        worker.join(timeout=2)
        while not lines.empty():
            line = lines.get_nowait()
            if line is not None:
                received.append(json.loads(line))
        stderr = p.stderr.read()
        assert "internal_error" in stderr
        assert "MOCK_DEBUG_NOISE" in stderr
        assert "MOCK_DEBUG_NOISE" not in json.dumps(received)
        assert "SECRET_SENTINEL" not in stderr
        assert "SECRET_SENTINEL" not in json.dumps(received)
    finally:
        if p.poll() is None:
            p.kill()
            p.wait(timeout=5)
        p.stdout.close()
        p.stderr.close()


def test_bad_config_exits_without_stdout_or_secret(tmp_path):
    p = tmp_path / "bad.toml"
    p.write_text('[adapter]\napi_key = "SECRET_SENTINEL"\n')
    r = subprocess.run([sys.executable, "-I", "-m", "openarm_mcp.server", "--config", str(p)],
                       input="", capture_output=True, text=True, timeout=10, env=ENV)
    assert r.returncode == 2
    assert r.stdout == ""
    assert "Invalid adapter configuration" in r.stderr
    assert "SECRET_SENTINEL" not in r.stderr


@pytest.mark.parametrize("args,exit_code", [(["--help"], 0), (["--unknown", "SECRET_SENTINEL"], 2)])
def test_cli_diagnostics_use_stderr_only(args, exit_code):
    r = subprocess.run([sys.executable, "-I", "-m", "openarm_mcp.server", *args],
                       capture_output=True, text=True, timeout=10, env=ENV)
    assert r.returncode == exit_code
    assert r.stdout == ""
    assert r.stderr
    assert "SECRET_SENTINEL" not in r.stderr
