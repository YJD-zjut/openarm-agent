"""Review-manifest and holdout regressions using synthetic records."""
import hashlib
import json
import unittest

from r02_core_context import bind_request, prepare_request
from r02_core_memory import Conditions, freeze, retrieve


def digest(value):
    return hashlib.sha256(value).hexdigest()


class FrozenMemoryTest(unittest.TestCase):
    def setUp(self):
        self.conditions = Conditions("Panda.sim", "controller-a", "world")
        self.candidate = {
            "execution_ref": "source/25", "session": "source", "family": "acquisition",
            "conditions": vars(self.conditions), "review_ref": "review-1",
            "observed_residual_world_m": [0.001, 0, 0],
            "visible_feedback": {"target_minus_actual_world_m": [0.001, 0, 0], "steps": 47},
        }
        self.reviews = json.dumps([{
            "review_ref": "review-1", "disposition": "eligible",
            "candidate_sha256": digest(json.dumps(self.candidate, sort_keys=True).encode()),
        }]).encode()

    def freeze(self, candidate, expected=None):
        return freeze([candidate], review_manifest=self.reviews,
                      expected_review_sha256=expected or digest(self.reviews))

    def test_only_reviewed_candidate_reaches_holdout(self):
        blob = self.freeze(self.candidate)
        for family, offered in [("acquisition", False), ("holdout", True)]:
            candidates, _ = retrieve(blob, expected_sha256=digest(blob), session="next",
                                     family=family, conditions=self.conditions)
            self.assertEqual(bool(candidates), offered)

    def test_raw_feedback_requires_explicit_scope(self):
        blob = self.freeze(self.candidate)
        candidates, omitted = retrieve(
            blob, expected_sha256=digest(blob), session="target", family="holdout",
            conditions=self.conditions, raw_feedback=True,
        )
        self.assertEqual(candidates, [])
        self.assertEqual(omitted, {"source/25": "raw_feedback_unreviewed"})

    def test_raw_and_distilled_requests_share_a_source(self):
        review, = json.loads(self.reviews)
        review["approved_views"] = ["residual", "raw_feedback"]
        self.reviews = json.dumps([review]).encode()
        blob = self.freeze(self.candidate)
        request = {"messages": [{"role": "system", "content": "Existing instructions"}], "tools": []}
        outputs = {}
        for arm in ("E1", "E3"):
            wire, audit = prepare_request(
                request, arm=arm, session="next", family="holdout", conditions=self.conditions,
                memory=blob, memory_sha256=digest(blob),
            )
            bound = bind_request(json.dumps(wire).encode(), audit)
            self.assertEqual(bound["offered"], ["source/25"])
            self.assertEqual(wire["tools"], request["tools"])
            outputs[arm], = json.loads(wire["messages"][0]["content"].rsplit("\n", 1)[-1])
        self.assertEqual(outputs["E1"]["past_tool_feedback"], self.candidate["visible_feedback"])
        self.assertEqual(outputs["E3"]["past_target_minus_actual_world_m"],
                         self.candidate["observed_residual_world_m"])

    def test_modified_candidate_stays_out(self):
        with self.assertRaisesRegex(ValueError, "no matching eligible review"):
            self.freeze({**self.candidate, "observed_residual_world_m": [0.1, 0, 0]})

    def test_changed_review_manifest_stays_out(self):
        with self.assertRaisesRegex(ValueError, "review manifest checksum mismatch"):
            self.freeze(self.candidate, expected=digest(b"previous review"))


if __name__ == "__main__":
    unittest.main()
