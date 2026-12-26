import unittest
from rua_r06.execution_provenance import trace


def events(status="motion_completed", execution="x"):
    return [
        {"kind":"decision", "id":"d", "intent":{"name":"move", "call_id":"q"}},
        {"kind":"execution", "id":"x", "decision":"d"},
        {"kind":"dispatch", "execution":"x", "cmd":{"xyz":[0,0,0.1]}},
        {"kind":"receipt", "call_id":"q", "result":{"execution":execution,"status":status}},
    ]


class ExecutionProvenance(unittest.TestCase):
    def test_binds_complete_chain(self):
        out=trace(events())
        self.assertEqual(out["counts"], {"bound": 1})
        self.assertEqual(out["records"][0]["provenance"], "bound")
        self.assertFalse(out["records"][0]["unknown"])

    def test_unknown_is_explicit_and_not_failure_label(self):
        out=trace(events("unknown"))
        self.assertEqual(out["unknown_execution_ids"], ["x"])
        self.assertTrue(out["claims"]["unknown_is_not_model_failure"])

    def test_mismatched_receipt_is_unbound(self):
        out=trace(events(execution="other"))
        self.assertIn("receipt_execution_mismatch", out["records"][0]["problems"])
        self.assertEqual(out["records"][0]["provenance"], "unbound")

    def test_missing_receipt_and_orphan_dispatch_are_visible(self):
        raw=events()[:-1] + [{"kind":"dispatch", "execution":"orphan", "cmd":{}}]
        out=trace(raw)
        self.assertIn("receipt_missing_or_duplicate", out["records"][0]["problems"])
        self.assertEqual(out["orphan_dispatch_execution_ids"], ["orphan"])

    def test_duplicate_receipt_is_not_collapsed(self):
        raw=events()+[{"kind":"receipt", "call_id":"q", "result":{"execution":"x","status":"motion_completed"}}]
        out=trace(raw)
        self.assertIn("receipt_missing_or_duplicate", out["records"][0]["problems"])
        self.assertEqual(out["records"][0]["receipt_count"], 2)

    def test_receipt_before_dispatch_is_unbound(self):
        raw=events()
        raw[2], raw[3] = raw[3], raw[2]
        out=trace(raw)
        self.assertIn("receipt_before_dispatch", out["records"][0]["problems"])
        self.assertEqual(out["records"][0]["provenance"], "unbound")

    def test_dispatch_before_execution_is_unbound(self):
        raw=events()
        raw[1], raw[2] = raw[2], raw[1]
        out=trace(raw)
        self.assertIn("dispatch_before_execution", out["records"][0]["problems"])
        self.assertEqual(out["records"][0]["provenance"], "unbound")

    def test_execution_before_decision_is_unbound(self):
        raw=events()
        raw[0], raw[1] = raw[1], raw[0]
        out=trace(raw)
        self.assertIn("execution_before_decision", out["records"][0]["problems"])
        self.assertEqual(out["records"][0]["provenance"], "unbound")

    def test_duplicate_receipt_keeps_unknown_visible(self):
        raw=events()+[{"kind":"receipt", "call_id":"q", "result":{"execution":"x", "status":"unknown"}}]
        out=trace(raw)
        self.assertTrue(out["records"][0]["unknown"])
        self.assertEqual(out["unknown_execution_ids"], ["x"])

    def test_non_dict_receipt_result_is_unbound_without_crash(self):
        raw=events(); raw[-1]["result"] = "malformed"
        out=trace(raw)
        self.assertIn("receipt_execution_mismatch", out["records"][0]["problems"])
        self.assertEqual(out["records"][0]["provenance"], "unbound")

    def test_orphan_execution_is_visible(self):
        raw=events()+[{"kind":"execution", "id":"unclaimed", "decision":"missing"}]
        out=trace(raw)
        self.assertEqual(out["orphan_execution_ids"], ["unclaimed"])

    def test_duplicate_execution_id_is_unbound(self):
        raw=events()+[{"kind":"execution", "id":"x", "decision":"d"}]
        out=trace(raw)
        self.assertIn("execution_duplicate_id", out["records"][0]["problems"])
        self.assertEqual(out["duplicate_execution_ids"], ["x"])
        self.assertEqual(out["records"][0]["provenance"], "unbound")

    def test_duplicate_decision_id_is_unbound(self):
        raw=events()+[{"kind":"decision", "id":"d", "intent":{"name":"move", "call_id":"q2"}}]
        out=trace(raw)
        self.assertIn("decision_duplicate_id", out["records"][0]["problems"])
        self.assertEqual(out["records"][0]["provenance"], "unbound")

    def test_malformed_decision_intent_is_unbound_without_crash(self):
        raw=events(); raw[0]["intent"] = "malformed"
        out=trace(raw)
        self.assertIn("receipt_missing_or_duplicate", out["records"][0]["problems"])
        self.assertEqual(out["records"][0]["provenance"], "unbound")

    def test_malformed_event_is_reported_without_crash(self):
        out=trace(["malformed"] + events())
        self.assertEqual(out["malformed_event_count"], 1)
        self.assertEqual(out["malformed_event_indices"], [0])
        self.assertEqual(out["counts"], {"bound": 1})

    def test_wall_and_step_time_reversal_is_reported(self):
        raw=events()
        for i, event in enumerate(raw):
            event["wall_ns"] = i + 10
            event["step"] = i + 2
        raw[-1]["wall_ns"] = 1
        raw[-1]["step"] = 0
        out=trace(raw)
        self.assertEqual(len(out["time_order_violations"]), 1)
        self.assertEqual(len(out["step_order_violations"]), 1)
        self.assertEqual(out["counts"], {"bound": 1})

if __name__ == "__main__": unittest.main()
