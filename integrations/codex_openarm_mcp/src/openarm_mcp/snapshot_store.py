"""Bounded captured-evidence cache, not an execution freshness gate.

ttl_seconds is retained as an advisory age window for API compatibility.
Evidence remains analyzable until count/memory eviction; its age never renews.
"""
from collections import OrderedDict
from copy import deepcopy
import json
import re
from threading import RLock
import time
from uuid import uuid4

from .errors import AdapterError


class SnapshotStore:
    def __init__(self, *, max_count=8, max_bytes=32 * 1024 * 1024, ttl_seconds=30., clock=time.monotonic):
        if (type(max_count) is not int or not 1 <= max_count <= 64
                or type(max_bytes) is not int or not 1 <= max_bytes <= 128 * 1024 * 1024
                or not 0 < ttl_seconds <= 3600):
            raise ValueError("Invalid snapshot cache limits")
        self.max_count, self.max_bytes, self.ttl = max_count, max_bytes, ttl_seconds
        self.clock, self._lock = clock, RLock()
        self._entries, self.used_bytes = OrderedDict(), 0

    def put(self, frames, *, decision_evidence=None, evidence_images=()):
        # deepcopy preserves immutable bytes identities, including large depth blobs.
        frames = deepcopy(frames)
        metadata, size = {}, 0
        for camera, frame in frames.items():
            metadata[camera] = {k: v for k, v in frame.items() if k not in ("image_bytes", "depth_bytes")}
            size += sum(len(frame.get(k) or b"") for k in ("image_bytes", "depth_bytes"))
        size += len(json.dumps(metadata, allow_nan=False).encode())
        size += len(json.dumps(decision_evidence, allow_nan=False).encode()) if decision_evidence is not None else 0
        size += sum(len(row['bytes']) for row in evidence_images)
        if size > self.max_bytes:
            raise AdapterError("snapshot_too_large", "Observation exceeds the snapshot memory limit.")
        sid = uuid4().hex
        with self._lock:
            while self._entries and (len(self._entries) >= self.max_count or self.used_bytes + size > self.max_bytes):
                _, entry = self._entries.popitem(last=False)
                self.used_bytes -= entry[2]
            self._entries[sid] = (self.clock(), frames, size, deepcopy(decision_evidence), deepcopy(evidence_images))
            self.used_bytes += size
        return sid

    def latest_id(self):
        """Latest captured evidence in this MCP process; never refresh timestamps."""
        with self._lock:
            if not self._entries:raise AdapterError('snapshot_required','Capture an observation first.')
            return next(reversed(self._entries))

    def get(self, snapshot_id):
        if type(snapshot_id) is not str or not re.fullmatch(r"[0-9a-f]{32}", snapshot_id):
            raise AdapterError("invalid_snapshot_id", "Invalid snapshot identifier.")
        with self._lock:
            entry = self._entries.get(snapshot_id)
            if entry is None:
                raise AdapterError("snapshot_not_found", "Snapshot was not captured or has been evicted.")
            created, frames, _, decision, evidence_images = entry
            age = max(0., self.clock() - created)
            result = {"snapshot_id": snapshot_id, "cache_age_seconds": age,
                      "cache_expired": False, "age_exceeds_advisory_window": age > self.ttl,
                      "analysis_usable":True,"requires_execution_revalidation":True,
                      "evidence_scope":"captured_observation_not_current_execution_state",
                      "frames": deepcopy(frames),
                      "cross_camera_synchronized": False,
                      "synchronization": "Each camera retains its own response, revision and original timestamps."}
            for frame in result["frames"].values():
                frame["freshness"] = "aged" if age > self.ttl else "unknown"
            if decision is not None:
                result['decision_evidence'] = deepcopy(decision)
                result['_evidence_images'] = deepcopy(evidence_images)
            return result


def public_snapshot(snapshot):
    return {**{k:v for k,v in snapshot.items() if k!='_evidence_images'}, "frames": {
        camera: {k: v for k, v in frame.items() if k not in ("image_bytes", "depth_bytes")}
        for camera, frame in snapshot["frames"].items()}}
