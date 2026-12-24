import json
import subprocess
import sys
import unittest
from pathlib import Path

from rua_r06m.capability_layers import UNKNOWN, record, report


class CapabilityLayersTest(unittest.TestCase):
    def test_missing_is_unknown_and_never_inferred(self):
        item = record("grasp", {"physical_potential": {"value": True, "source": "body"}})
        self.assertEqual(item.layers["used"].value, UNKNOWN)
        self.assertIn("incomplete_layer_evidence", item.findings)

    def test_tool_offer_does_not_count_as_use(self):
        item = record("preview", {
            "physical_potential": {"value": True, "source": "body"},
            "implemented": {"value": True, "source": "code"},
            "authorized": {"value": True, "source": "policy"},
            "exposed": {"value": True, "source": "tool_wire"},
            "used": {"value": False, "source": "agent_wire"},
        })
        self.assertEqual(item.evidence_quality, "explicitly_not_used")
        self.assertEqual(item.findings, ())

    def test_contradictory_evidence_is_not_silently_repaired(self):
        item = record("dispatch", {
            "authorized": {"value": False, "source": "policy"},
            "exposed": {"value": True, "source": "api"},
            "used": {"value": True, "source": "event"},
        })
        self.assertIn("exposed_without_confirmed_authority", item.findings)
        self.assertIn("use_without_confirmed_authority", item.findings)

    def test_json_report_is_stable(self):
        out = report([{"name": "read", "layers": {"used": {"value": True, "source": "event"}}}])
        self.assertEqual(out["summary"]["capabilities"], 1)
        self.assertEqual(out["records"][0]["layers"]["used"]["value"], True)

    def test_cli_self_controls(self):
        module = Path(__file__).with_name("capability_layers.py")
        proc = subprocess.run([sys.executable, str(module)], input="[]\n", text=True,
                              capture_output=True, check=True)
        self.assertEqual(json.loads(proc.stdout)["summary"]["capabilities"], 0)


if __name__ == "__main__":
    unittest.main()
