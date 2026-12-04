"""In-memory HTTP fixtures. These tests do NOT contact the real RobotBridge."""
import base64
from copy import deepcopy
import io
import json
from pathlib import Path
from unittest.mock import patch
import zlib

import pytest
from PIL import Image

from openarm_mcp.bridge_reader import BridgeReader, HOST, PORT
from openarm_mcp.errors import AdapterError
from openarm_mcp.observation_decode import decode_observation, preload_decoder


def payload(camera="d435"):
    out = io.BytesIO()
    Image.new("RGB", (4, 3), "red").save(out, format="JPEG")
    stamp = 1_796_000_000_000_000_000
    return {"image": {"encoding": "jpeg", "camera_id": camera, "camera_serial": "MOCK_CAMERA",
                      "camera_timestamp_ms": stamp / 1e6, "camera_timestamp_domain": "timestamp_domain.global_time",
                      "received_unix_ns": stamp, "data_base64": base64.b64encode(out.getvalue()).decode()},
            "joint_state": {"name": [f"openarm_right_joint{i}" for i in range(1, 8)],
                            "position": [0.] * 7, "velocity": [], "effort": [], "stamp_ns": stamp,
                            "received_unix_ns": stamp},
            "rgbd": {"intrinsics": {"width": 4, "height": 3, "fx": 2., "fy": 2., "ppx": 2., "ppy": 1.,
                                    "model": "none", "coeffs": []},
                     "received_unix_ns": stamp, "color_timestamp_ms": stamp / 1e6,
                     "depth_timestamp_ms": stamp / 1e6, "color_timestamp_domain": "timestamp_domain.global_time",
                     "depth_timestamp_domain": "timestamp_domain.global_time", "depth_from_color": None},
            "revision": f'{"global" if camera == "d415" else "local"}:{stamp}:{stamp}',
            "depth_m_f32le_zlib_base64": base64.b64encode(zlib.compress(b"\x00\x00\x80\x3f" * 12)).decode()}


class FakeSocket:
    def settimeout(self, timeout):
        assert timeout > 0
    def fileno(self):
        return 1


class FakeResponse:
    status = 200
    def __init__(self, data, *, headers=None, status=200):
        self.body = io.BytesIO(data)
        self.headers = {"Content-Type": "application/json", "Content-Length": str(len(data))}
        self.headers.update(headers or {})
        self.status = status
    def getheader(self, key, default=None):
        return self.headers.get(key, default)
    def read1(self, size):
        return self.body.read(size)


class FakeConnection:
    def __init__(self, response):
        self.response, self.sock, self.closed, self.requests = response, FakeSocket(), False, []
    def connect(self):
        pass
    def request(self, method, route, headers):
        self.requests.append((method, route))
    def getresponse(self):
        return self.response
    def close(self):
        self.closed = True


def test_fixed_get_and_closed_connection():
    c = FakeConnection(FakeResponse(json.dumps(payload()).encode()))
    with patch("openarm_mcp.bridge_reader.http.client.HTTPConnection", return_value=c) as factory:
        result = BridgeReader().get_json("/observation/local_rgbd")
    assert result["revision"].startswith("local:")
    factory.assert_called_once_with(HOST, PORT, timeout=2.)
    assert c.requests == [("GET", "/observation/local_rgbd")]
    assert c.closed


@pytest.mark.parametrize("route,method", [("/execute", "GET"), ("http://evil/", "GET"),
    ("/health?url=evil", "GET"), ("//evil/health", "GET"), ("/health", "POST"),
    ("/health", "DELETE"), ("/health", "PATCH"), ("/health", "PUT")])
def test_disallowed_request_never_opens_connection(route, method):
    with patch("openarm_mcp.bridge_reader.http.client.HTTPConnection") as factory:
        with pytest.raises(AdapterError, match="fixed"):
            BridgeReader().get_json(route, method=method)
        factory.assert_not_called()


@pytest.mark.parametrize("status,headers,body,code", [
    (302, {"Location": "http://evil/"}, b"", "redirect_denied"),
    (200, {"Content-Type": "text/html"}, b"{}", "invalid_payload"),
    (200, {"Content-Encoding": "gzip"}, b"{}", "invalid_payload"),
    (200, {"Content-Length": "999999999"}, b"{}", "response_too_large"),
    (200, {"Content-Length": "invalid"}, b"{}", "response_too_large"),
    (200, {}, b"{", "invalid_payload"), (200, {}, b"[]", "invalid_payload"),
    (200, {}, b'{"x": NaN}', "invalid_payload"),
    (200, {"Content-Length": "10"}, b"{}", "invalid_payload"),
    (503, {}, b'{"error":"joint_state_missing_or_stale"}', "joint_state_missing_or_stale"),
])
def test_http_validation(status, headers, body, code):
    c = FakeConnection(FakeResponse(body, status=status, headers=headers))
    with patch("openarm_mcp.bridge_reader.http.client.HTTPConnection", return_value=c):
        with pytest.raises(AdapterError) as error:
            BridgeReader().get_json("/health")
    assert error.value.code == code
    assert c.closed


def test_streamed_response_limit():
    c = FakeConnection(FakeResponse(b" " * 101, headers={"Content-Length": None}))
    with patch("openarm_mcp.bridge_reader.http.client.HTTPConnection", return_value=c):
        with pytest.raises(AdapterError) as error:
            BridgeReader(max_response=100).get_json("/health")
    assert error.value.code == "response_too_large"


def test_wrong_image_format_is_not_reported_as_jpeg():
    p = payload(); buffer = io.BytesIO()
    Image.new("RGB", (4, 3)).save(buffer, format="PNG")
    p["image"]["data_base64"] = base64.b64encode(buffer.getvalue()).decode()
    d = decode_observation(p, "d435", source="mock_fixture")
    assert d["image_bytes"] is None and "image" in d["errors"]


def test_compressed_depth_trailing_bytes_and_wrong_intrinsics_dimensions():
    for mutation in ("trailing", "dimensions"):
        p = payload()
        if mutation == "trailing":
            raw = base64.b64decode(p["depth_m_f32le_zlib_base64"])
            p["depth_m_f32le_zlib_base64"] = base64.b64encode(raw + b"trailing").decode()
        else:p["rgbd"]["intrinsics"]["width"] += 1
        d = decode_observation(p, "d435", source="mock_fixture")
        assert d["depth_bytes"] is None and d["status"] == "partial"


@pytest.mark.parametrize("exc,code", [(TimeoutError(), "bridge_timeout"),
                                      (ConnectionRefusedError(), "bridge_unavailable")])
def test_timeout_and_disconnect(exc, code):
    c = FakeConnection(None)
    with patch.object(c, "connect", side_effect=exc), patch(
            "openarm_mcp.bridge_reader.http.client.HTTPConnection", return_value=c):
        with pytest.raises(AdapterError) as error:
            BridgeReader().get_json("/health")
    assert error.value.code == code and c.closed


def test_rgb_only_fallback_does_not_merge_separate_frames():
    p = payload()
    p.pop("rgbd"); p.pop("depth_m_f32le_zlib_base64"); p.pop("revision")
    with patch.object(BridgeReader, "get_json", side_effect=[
        AdapterError("local_rgbd_not_configured", "Unavailable"), p]) as method:
        d = BridgeReader().read("D435")
    assert method.call_count == 2
    assert d["status"] == "partial" and d["depth_bytes"] is None
    assert d["revision_origin"] == "derived_from_response_timestamps"


def test_full_payload_reuses_legacy_decoder():
    preload_decoder()
    d = decode_observation(payload(), "d435", source="mock_fixture")
    assert d["status"] == "complete" and d["depth_bytes"] == b"\x00\x00\x80\x3f" * 12
    assert d["source"] == "mock_fixture" and not d["verified"]
    assert d["pairing"] == "legacy_rgbd_joint_timestamp_checked"


@pytest.mark.parametrize("change,missing", [
    (lambda d: d["image"].update(data_base64="not_jpeg"), "image"),
    (lambda d: d["rgbd"].pop("intrinsics"), "intrinsics"),
    (lambda d: d.pop("joint_state"), "joint_state"),
    (lambda d: d.update(revision="local:1:2"), "revision"),
    (lambda d: d["image"].update(received_unix_ns=0), "image"),
    (lambda d: d["rgbd"].update(depth_timestamp_ms=0), "depth"),
    (lambda d: d.update(depth_m_f32le_zlib_base64="bad"), "depth"),
    (lambda d: d.update(depth_m_f32le_zlib_base64=base64.b64encode(zlib.compress(b"x" * 5000)).decode()), "depth"),
    (lambda d: d["joint_state"].update(velocity=[1]), "joint_state"),
])
def test_component_errors_return_partial_truth(change, missing):
    p = payload(); change(p)
    d = decode_observation(p, "d435", source="mock_fixture")
    assert missing in d["errors"]
    assert d["status"] != "complete" and d["depth_bytes"] is None


def test_sealed_historical_pair_uses_same_decoder():
    import numpy as np
    folder = Path(__file__).resolve().parents[3] / "baselines/20261130_agent_grasp_lift_v1/snapshot/project/results/agent_restart_20261130_1796009473715929446/after_completed_closure"
    for camera in ("d415", "d435"):
        p = json.loads((folder / f"{camera}.json").read_text())
        p["image"]["data_base64"] = base64.b64encode((folder / f"{camera}.jpg").read_bytes()).decode()
        raw = np.asarray(np.load(folder / f"{camera}_depth.npy", allow_pickle=False), dtype="<f4").tobytes()
        p["depth_m_f32le_zlib_base64"] = base64.b64encode(zlib.compress(raw)).decode()
        d = decode_observation(p, camera, source="historical_replay")
        assert d["status"] == "complete" and d["depth_bytes"] == raw
        assert d["source"] == "historical_replay" and d["freshness"] == "unknown"
