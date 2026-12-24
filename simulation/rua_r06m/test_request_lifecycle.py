import json
import tempfile
import unittest
from pathlib import Path

from rua_r06m.request_lifecycle import audit


class RequestLifecycleTest(unittest.TestCase):
    def write(self, rows):
        directory = Path(tempfile.mkdtemp())
        path = directory / "request.jsonl"
        path.write_text("\n".join(json.dumps(row) for row in rows) + "\n")
        return path

    def test_completed_request(self):
        path = self.write([
            {"event": "post_intent", "request_id": "r", "run_id": "x", "endpoint": {"pid": 1}},
            {"event": "accepted", "request_id": "r", "run_id": "x", "endpoint": {"pid": 1}},
            {"event": "transport_response", "request_id": "r", "run_id": "x", "endpoint": {"pid": 1}},
        ])
        result = audit([path], expected_run="x")
        self.assertEqual(result["summary"]["completed"], 1)

    def test_missing_response_stays_pending(self):
        path = self.write([{"event": "post_intent", "request_id": "r", "run_id": "x"}])
        result = audit([path], expected_run="x")
        self.assertEqual(result["requests"][0]["status"], "pending_or_unknown")

    def test_duplicate_and_identity_mismatch(self):
        path = self.write([
            {"event": "post_intent", "request_id": "r", "run_id": "x", "endpoint": {"pid": 1}},
            {"event": "post_intent", "request_id": "r", "run_id": "x", "endpoint": {"pid": 2}},
            {"event": "transport_response", "request_id": "r", "run_id": "y", "endpoint": {"pid": 2}},
        ])
        row = audit([path], expected_run="x")["requests"][0]
        self.assertIn("post_intent_count", row["issues"])
        self.assertIn("run_identity_mismatch", row["issues"])
        self.assertIn("endpoint_identity_mismatch", row["issues"])

    def test_runtime_journal_layout_counts_samples_without_rejecting_them(self):
        identity = {
            "request_id": "r",
            "run_id": "x",
            "bridge_id": "b",
            "worker_pid": 7,
            "service_id": "s",
            "model_revision": "m",
            "gpu": "0",
        }
        path = self.write([
            {"event": "post_intent", "request_id": "r", "run_id": "x",
             "endpoint": {"worker_pid": 7, "service_id": "s", "model_revision": "m", "gpu": "0"}},
            {"event": "accepted", "request_id": "r", "identity": identity},
            {"event": "sample", "request_id": "r", "worker_event": {"phase": "prefill_started", "identity": identity}},
            {"event": "sample", "request_id": "r", "worker_event": {"phase": "first_token", "identity": identity}},
            {"event": "transport_response", "request_id": "r", "response_fingerprint": "abc"},
        ])
        result = audit([path], expected_run="x")
        self.assertEqual(result["summary"], {
            "total": 1, "completed": 1, "unknown": 0,
            "pending_or_unknown": 0, "anomalous": 0, "malformed_lines": 0,
        })
        self.assertEqual(result["requests"][0]["sample_count"], 2)
        self.assertEqual(result["requests"][0]["latest_phase"], "first_token")

    def test_runtime_pending_request_stays_unknown(self):
        identity = {"request_id": "r", "run_id": "x", "worker_pid": 7}
        path = self.write([
            {"event": "post_intent", "request_id": "r", "run_id": "x", "endpoint": {"worker_pid": 7}},
            {"event": "accepted", "request_id": "r", "identity": identity},
            {"event": "sample", "request_id": "r", "worker_event": {"phase": "prefill_started", "identity": identity}},
        ])
        row = audit([path], expected_run="x")["requests"][0]
        self.assertEqual(row["status"], "pending_or_unknown")
        self.assertEqual(row["latest_phase"], "prefill_started")

    def test_client_timeout_is_unknown_not_completed_or_malformed(self):
        path = self.write([
            {"event": "post_intent", "request_id": "r", "run_id": "x", "monotonic_ns": 1},
            {"event": "accepted", "request_id": "r", "run_id": "x", "monotonic_ns": 2},
            {"event": "unresolved", "request_id": "r", "cause": "TimeoutError",
             "automatic_resubmission": False, "monotonic_ns": 3},
        ])
        result = audit([path], expected_run="x")
        self.assertEqual(result["summary"]["unknown"], 1)
        self.assertEqual(result["summary"]["malformed_lines"], 0)
        self.assertEqual(result["requests"][0]["terminal_event"], "unresolved")

    def test_late_response_after_unresolved_is_conflict(self):
        path = self.write([
            {"event": "post_intent", "request_id": "r", "run_id": "x", "monotonic_ns": 1},
            {"event": "accepted", "request_id": "r", "run_id": "x", "monotonic_ns": 2},
            {"event": "unresolved", "request_id": "r", "monotonic_ns": 3},
            {"event": "transport_response", "request_id": "r", "monotonic_ns": 4},
        ])
        row = audit([path], expected_run="x")["requests"][0]
        self.assertEqual(row["status"], "anomalous")
        self.assertIn("terminal_event_duplicate_or_conflict", row["issues"])

    def test_response_before_acceptance_is_anomalous(self):
        path = self.write([
            {"event": "post_intent", "request_id": "r", "run_id": "x", "monotonic_ns": 1},
            {"event": "transport_response", "request_id": "r", "run_id": "x", "monotonic_ns": 2},
            {"event": "accepted", "request_id": "r", "run_id": "x", "monotonic_ns": 3},
        ])
        row = audit([path], expected_run="x")["requests"][0]
        self.assertEqual(row["status"], "anomalous")
        self.assertIn("lifecycle_order", row["issues"])

    def test_response_before_intent_is_anomalous(self):
        path = self.write([
            {"event": "transport_response", "request_id": "r", "run_id": "x", "monotonic_ns": 1},
            {"event": "post_intent", "request_id": "r", "run_id": "x", "monotonic_ns": 2},
            {"event": "accepted", "request_id": "r", "run_id": "x", "monotonic_ns": 3},
        ])
        row = audit([path], expected_run="x")["requests"][0]
        self.assertEqual(row["status"], "anomalous")
        self.assertIn("lifecycle_order", row["issues"])

    def test_identity_mismatch_and_duplicate_terminal_are_anomalous(self):
        path = self.write([
            {"event": "post_intent", "request_id": "r", "run_id": "x", "monotonic_ns": 1},
            {"event": "accepted", "request_id": "r", "run_id": "x", "identity": {"request_id": "other"}, "monotonic_ns": 2},
            {"event": "transport_response", "request_id": "r", "run_id": "x", "monotonic_ns": 3},
            {"event": "transport_response", "request_id": "r", "run_id": "x", "monotonic_ns": 4},
        ])
        row = audit([path], expected_run="x")["requests"][0]
        self.assertEqual(row["status"], "anomalous")
        self.assertIn("request_identity_mismatch", row["issues"])
        self.assertIn("terminal_event_duplicate_or_conflict", row["issues"])

    def test_non_monotonic_event_clock_is_anomalous(self):
        path = self.write([
            {"event": "post_intent", "request_id": "r", "run_id": "x", "monotonic_ns": 10},
            {"event": "accepted", "request_id": "r", "run_id": "x", "monotonic_ns": 8},
            {"event": "transport_response", "request_id": "r", "run_id": "x", "monotonic_ns": 12},
        ])
        row = audit([path], expected_run="x")["requests"][0]
        self.assertEqual(row["status"], "anomalous")
        self.assertIn("event_clock_order", row["issues"])


if __name__ == "__main__":
    unittest.main()
