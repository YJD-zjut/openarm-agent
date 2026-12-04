"""Explicit finite live read-only acceptance; not part of the offline pytest suite.

Never starts/stops a bridge, SSH tunnel, ROS node, controller, camera or driver.
Does not change any Codex profile. A failed connection is not device-offline proof.
"""
import asyncio
import hashlib
import json
from pathlib import Path
import sys
from datetime import datetime, timezone

import anyio
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from openarm_mcp.bridge_reader import BridgeReader
from openarm_mcp.errors import AdapterError


async def verify():
    report = {"checked_at_utc": datetime.now(timezone.utc).isoformat(),
              "kind": "actual_loopback_read_attempt", "robot_commands": 0,
              "devices_started_or_stopped": 0, "codex_profile_modified": False,
              "D415_online": "unverified", "D435_online": "unverified",
              "joint_updates_continuous": "unverified", "checks": {}}
    try:
        report["health"] = await anyio.to_thread.run_sync(BridgeReader().get_json, "/health")
    except AdapterError as error:
        report["health"] = {"valid": False, "error": error.code}
    root = Path(__file__).resolve().parent
    with (root / "acceptance/stage3_2/live.stderr.log").open("w") as err:
        with anyio.fail_after(75):
            async with stdio_client(StdioServerParameters(command=sys.executable,
                args=["-I", "-m", "openarm_mcp.server", "--bridge"]), errlog=err) as streams:
                async with ClientSession(*streams) as client:
                    await client.initialize()
                    report["tools"] = [t.name for t in (await client.list_tools()).tools]
                    snapshot = await client.call_tool("get_robot_snapshot", {})
                    report["snapshot"] = snapshot.structured_content
                    sid = snapshot.structured_content.get("snapshot_id")
                    for camera in ("D415", "D435"):
                        for name in ("get_camera_image", "get_camera_depth", "get_camera_intrinsics", "get_robot_state"):
                            result = await client.call_tool(name, {"camera_name": camera, "snapshot_id": sid})
                            body = result.structured_content
                            images = [c for c in result.content if c.type == "image"]
                            item = {"is_error": result.is_error, "metadata": body,
                                    "image_content_count": len(images),
                                    "acceptance": "passed" if not result.is_error and body.get("valid") else "not_verified"}
                            if name == "get_camera_depth" and body.get("resource_uri"):
                                import base64
                                resource = await client.read_resource(body["resource_uri"])
                                raw = base64.b64decode(resource.contents[0].blob)
                                item.update(depth_byte_length=len(raw), depth_sha256=hashlib.sha256(raw).hexdigest())
                            report["checks"][camera + ":" + name] = item
                            if name == "get_camera_image" and item["acceptance"] == "passed":
                                report[camera + "_online"] = "observed_via_bridge"
                    # Fresh observations remain fresh requests, not cached revisions.
                    await anyio.sleep(.1)
                    again = await client.call_tool("get_robot_snapshot", {})
                    report["second_snapshot"] = again.structured_content
                    advances = []
                    for camera in ("d415", "d435"):
                        first = report["snapshot"]["frames"].get(camera, {}).get("components", {}).get("joint_state", {})
                        second = report["second_snapshot"]["frames"].get(camera, {}).get("components", {}).get("joint_state", {})
                        if first.get("stamp_ns") and second.get("stamp_ns"):
                            advances.append(second["stamp_ns"] > first["stamp_ns"])
                    if advances:
                        report["joint_updates_continuous"] = ("observed_advancing_across_two_reads" if all(advances)
                                                               else "not_demonstrated_in_two_reads")
                    report["fresh_reads_completed"] = 2
                    report["action_request_rejected"] = (await client.call_tool("close_gripper", {})).is_error
    return report


if __name__ == "__main__":
    result = asyncio.run(verify())
    root = Path(__file__).resolve().parent
    destination = root / "acceptance/stage3_2/live_readonly.json"
    destination.write_text(json.dumps(result, indent=2, ensure_ascii=False))
    print(json.dumps({"report": str(destination), "health": result["health"],
                      "checks": {k: v["acceptance"] for k, v in result["checks"].items()},
                      "action_request_rejected": result["action_request_rejected"]}, ensure_ascii=False))
