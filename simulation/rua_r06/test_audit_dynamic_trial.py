import json
import tempfile
import unittest
from pathlib import Path

from rua_r06.audit_dynamic_trial import audit


class DynamicTrialAudit(unittest.TestCase):
    def make_run(self, *, monitor=False, unknown=False, changed=False):
        root = Path(tempfile.mkdtemp())
        events = [
            {"kind": "start"},
            {"kind": "decision", "intent": {"name": "observe"}, "source": "self"},
            {"kind": "decision", "intent": {"name": "monitor_next_move" if monitor else "move"},
             "source": "self"},
            {"kind": "dispatch", "execution": "e1", "cmd": {"xyz": [0, 0, 0.1]}},
        ]
        if unknown:
            events.append({"kind": "isolated", "execution": "e1",
                           "reason": "load continuity unknown", "unknown": True})
        events.append({"kind": "end"})
        (root / ("a" * 32 + ".jsonl")).write_text(
            "\n".join(json.dumps(x) for x in events) + "\n")
        (root / "clock.jsonl").write_text(
            json.dumps({"kind": "renderer_change_after_sample", "step": 10}) + "\n"
            if changed else "")
        (root / "1.response").write_text(json.dumps({"choices": [{
            "message": {"content": "", "tool_calls": []},
            "finish_reason": "stop"}]}))
        return root

    def test_unknown_is_reported_without_model_attribution(self):
        out = audit(self.make_run(unknown=True))
        self.assertEqual(len(out["unknown_events"]), 1)
        self.assertTrue(out["claims"]["unknown_is_not_model_failure"])
        self.assertEqual(out["monitor_tool_calls"], 0)

    def test_monitor_usage_is_observed_not_required(self):
        out = audit(self.make_run(monitor=True))
        self.assertEqual(out["monitor_tool_calls"], 1)
        self.assertTrue(out["claims"]["watch_tool_not_used_is_not_tool_failure"])

    def test_no_monitor_is_not_misreported_as_dispatch(self):
        out = audit(self.make_run(monitor=False))
        self.assertEqual(out["dispatch_names"], [])
        self.assertEqual(out["decision_names"][-1], "move")

    def test_renderer_change_is_read_from_clock_stream(self):
        out = audit(self.make_run(changed=True))
        self.assertEqual(len(out["renderer_changes"]), 1)
        self.assertEqual(out["renderer_changes"][0]["step"], 10)
