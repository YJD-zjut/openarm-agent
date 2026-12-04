from copy import deepcopy

import pytest

from openarm_mcp.errors import AdapterError
from openarm_mcp.observation_decode import decode_observation
from openarm_mcp.snapshot_store import SnapshotStore, public_snapshot
from test_bridge_reader import payload


def frame(camera="d435"):
    return decode_observation(payload(camera), camera, source="mock_fixture")


def test_repeat_read_keeps_bytes_revision_and_does_not_mutate_cache():
    store = SnapshotStore(); f = frame(); sid = store.put({"d435": f})
    a = store.get(sid); b = store.get(sid)
    assert a["frames"]["d435"]["image_bytes"] is f["image_bytes"]
    assert a["frames"]["d435"]["depth_bytes"] is f["depth_bytes"]
    assert a["frames"] == b["frames"]
    a["frames"]["d435"]["revision"] = "tampered"
    assert store.get(sid)["frames"]["d435"]["revision"] == f["revision"]
    assert "depth_bytes" not in public_snapshot(b)["frames"]["d435"]


def test_age_is_advisory_without_refetch_or_timestamp_rewrite():
    now = [0.]; store = SnapshotStore(clock=lambda: now[0], ttl_seconds=1)
    sid = store.put({"d435": frame()}); now[0] = 2
    result = store.get(sid)
    assert not result["cache_expired"]
    assert result["age_exceeds_advisory_window"] and result["analysis_usable"]
    assert result["requires_execution_revalidation"]
    assert result["frames"]["d435"]["freshness"] == "aged"


def test_count_and_memory_eviction():
    store = SnapshotStore(max_count=1)
    first = store.put({"d435": frame()}); second = store.put({"d415": frame("d415")})
    with pytest.raises(AdapterError):store.get(first)
    assert store.get(second)["cross_camera_synchronized"] is False
    one_size = store.used_bytes
    bounded = SnapshotStore(max_count=8, max_bytes=one_size + 10)
    first = bounded.put({"d415": frame("d415")})
    second = bounded.put({"d415": frame("d415")})
    assert bounded.used_bytes <= bounded.max_bytes
    with pytest.raises(AdapterError):bounded.get(first)
    with pytest.raises(AdapterError):SnapshotStore(max_bytes=1).put({"d435": frame()})


@pytest.mark.parametrize("sid", [None, "../secret", "http://evil", "a" * 32])
def test_unknown_or_invalid_snapshot_fails(sid):
    with pytest.raises(AdapterError):SnapshotStore().get(sid)


def test_two_camera_revisions_remain_distinct():
    store = SnapshotStore(); sid = store.put({c: frame(c) for c in ("d415", "d435")})
    d = store.get(sid)
    assert d["frames"]["d415"]["revision"].startswith("global:")
    assert d["frames"]["d435"]["revision"].startswith("local:")
    assert not d["cross_camera_synchronized"]
