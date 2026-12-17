"""Review-manifest and holdout regressions using synthetic records."""
import hashlib
import json
import unittest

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

    def test_modified_candidate_stays_out(self):
        with self.assertRaisesRegex(ValueError, "no matching eligible review"):
            self.freeze({**self.candidate, "observed_residual_world_m": [0.1, 0, 0]})

    def test_changed_review_manifest_stays_out(self):
        with self.assertRaisesRegex(ValueError, "review manifest checksum mismatch"):
            self.freeze(self.candidate, expected=digest(b"previous review"))


if __name__ == "__main__":
    unittest.main()
