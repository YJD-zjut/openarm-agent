import asyncio
import base64
from pathlib import Path
import time
from unittest.mock import patch

import pytest
from mcp import types

from openarm_mcp.contracts import OBSERVATION_TOOL_NAMES
from openarm_mcp.errors import AdapterError
from openarm_mcp.observation_decode import decode_observation
from openarm_mcp.observation_tools import ObservationTools
from openarm_mcp.server import create_server
from openarm_mcp.snapshot_store import SnapshotStore
from test_bridge_reader import payload


class MockReader:
    def __init__(self):self.calls = []
    def read(self, camera):
        self.calls.append(camera)
        return decode_observation(payload(camera), camera, source="mock_fixture")


def test_five_tools_same_snapshot_without_refetch_or_text_binary():
    reader = MockReader(); service = ObservationTools(reader=reader)
    snap, content = service.call("get_robot_snapshot", {})
    sid = snap["snapshot_id"]
    assert reader.calls == ["d415", "d435"] and not snap["cross_camera_synchronized"]
    assert len([c for c in content if c.type == "image"]) == 2
    assert "image_bytes" not in snap["frames"]["d435"]
    for name in OBSERVATION_TOOL_NAMES:
        args = {"snapshot_id": sid, "camera_names": ["D435"]} if name == "get_robot_snapshot" else {
            "snapshot_id": sid, "camera_name": "D435"}
        body, extra = service.call(name, args)
        assert body["valid"] and not body["verified"]
        if name != "get_robot_snapshot":assert body["source"] == "mock_fixture"
        if name == "get_camera_depth":
            assert not body["fully_corrected_color_camera_z"]
            resource = service.read_resource(body["resource_uri"])
            assert base64.b64decode(resource.contents[0].blob) == b"\x00\x00\x80\x3f" * 12
        if name == "get_robot_state":assert body["gripper"] is None and body["tcp_pose"] is None
    assert len(reader.calls) == 2


@pytest.mark.parametrize("args", [{"url": "http://evil"}, {"method": "POST"},
    {"camera_name": "left"}, {"camera_name": "D435", "snapshot_id": "../secret"}])
def test_invalid_arguments_do_not_read_bridge(args):
    reader = MockReader(); service = ObservationTools(reader=reader)
    with pytest.raises(AdapterError):service.call("get_camera_image", args)
    assert not reader.calls


def test_partial_snapshot_preserves_one_camera_and_reports_other_failure():
    reader = MockReader()
    original = reader.read
    def read(camera):
        if camera == "d415":raise AdapterError("bridge_timeout", "Timeout")
        return original(camera)
    reader.read = read
    body, content = ObservationTools(reader=reader).call("get_robot_snapshot", {})
    assert body["status"] == "partial"
    assert body["frames"]["d415"]["errors"]["transport"] == "bridge_timeout"
    assert len([c for c in content if c.type == "image"]) == 1


def test_aged_depth_resource_remains_analyzable_but_arbitrary_resources_are_rejected():
    now = [0.]; service = ObservationTools(reader=MockReader(), store=SnapshotStore(clock=lambda: now[0], ttl_seconds=1))
    body, _ = service.call("get_camera_depth", {"camera_name": "D435"})
    original=service.read_resource(body["resource_uri"])
    now[0] = 2
    assert service.read_resource(body["resource_uri"])==original
    aged,_=service.call("get_camera_depth",{"camera_name":"D435","snapshot_id":body["snapshot_id"]})
    assert aged["freshness"]=="aged" and aged["requires_execution_revalidation"]
    for uri in ("file:///etc/passwd", "http://127.0.0.1:18765/health", "openarm://snapshots/../secret"):
        with pytest.raises(AdapterError):service.read_resource(uri)


def test_sdk_handler_offloads_blocking_reads_and_remains_responsive():
    class SlowReader(MockReader):
        def read(self, camera):
            time.sleep(.15)
            return super().read(camera)
    async def exercise():
        server = create_server(ObservationTools(reader=SlowReader()))
        handler = server.get_request_handler("tools/call").handler
        ticks = []
        async def ticker():
            for _ in range(6):
                await asyncio.sleep(.01); ticks.append(1)
        result, _ = await asyncio.gather(handler(None, types.CallToolRequestParams(
            name="get_camera_image", arguments={"camera_name": "D435"})), ticker())
        assert not result.is_error and len(ticks) == 6
    asyncio.run(exercise())
