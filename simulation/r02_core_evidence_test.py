"""Core consumption checks on the shared historical fixture."""
import copy
import json
import unittest
from pathlib import Path

from r02_core_evidence import project


class EvidenceTest(unittest.TestCase):
    def setUp(self):
        self.fixture = json.loads(Path(__file__).with_name("r02_b9.json").read_text())
        self.events = copy.deepcopy(self.fixture["events"])

    def project(self):
        ledger = "\n".join(map(json.dumps, self.events)).encode()
        return project(ledger)["records"][0]

    def test_real_exchange(self):
        record = self.project()
        reference = self.fixture["reference"]
        self.assertEqual(record["execution_ref"], reference["execution"])
        self.assertEqual(record["evidence_refs"]["receipt"], reference["receipt"])
        self.assertEqual(record["information"]["effective_input"], "unknown")
        self.assertIsNone(record["effects"]["task"])

    def test_missing_receipt(self):
        receipt = self.fixture["reference"]["receipt"]
        self.events = [event for event in self.events if event["id"] != receipt]
        record = self.project()
        self.assertEqual(record["coverage"], "incomplete")
        self.assertIsNone(record["receipt"])

    def test_interrupted_boundary(self):
        boundary = next(e for e in self.events if e["kind"] == "boundary")
        boundary["proof"]["status"] = "interrupted"
        boundary["proof"]["first"] = {"reason": "synthetic"}
        self.assertEqual(self.project()["coverage"], "conflict")

    def test_revision_mismatch(self):
        boundary = next(e for e in self.events if e["kind"] == "boundary")
        boundary["proof"]["revision"] = "wrong"
        with self.assertRaisesRegex(ValueError, "boundary revision mismatch"):
            self.project()


if __name__ == "__main__":
    unittest.main()
